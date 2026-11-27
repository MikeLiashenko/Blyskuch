#include "Weather/BlyskuchWeather.h"

#include "Components/AudioComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "Components/VolumetricCloudComponent.h"
#include "Components/LightComponent.h"
#include "Components/PostProcessComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "RenderingThread.h"
#include "RHICommandList.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MaterialShared.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Camera/PlayerCameraManager.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchWeather, Log, All);

namespace
{
	constexpr float Grav = 9.81f;
	constexpr float StepReal = 0.25f;      // simulation step, real seconds
	constexpr int32 ColumnsPerStep = 2048; // thermodynamic columns refreshed per step
	constexpr float MapHalf = 32000.f;

	float Es(float Tc) { return 6.112f * FMath::Exp(17.67f * Tc / (Tc + 243.5f)); }
	float Pres(float Z) { return 1013.25f * FMath::Exp(-Z / 8000.f); }

	/** saturated (pseudo-)adiabatic lapse rate, K/m */
	float MoistLapse(float Tc, float Z)
	{
		const float T = Tc + 273.15f;
		const float P = Pres(Z);
		const float E = Es(Tc);
		const float Rs = 0.622f * E / FMath::Max(P - E, 1.f);
		constexpr float Lv = 2.5e6f, Rd = 287.f, Cp = 1004.f;
		return Grav * (1.f + Lv * Rs / (Rd * T)) / (Cp + Lv * Lv * Rs * 0.622f / (Rd * T * T));
	}

	float Hash(int32 A, int32 B)
	{
		uint32 H = uint32(A) * 374761393u + uint32(B) * 668265263u;
		H = (H ^ (H >> 13)) * 1274126177u;
		return float(H & 0xFFFFFF) / float(0xFFFFFF);
	}

	FVector2D RightPerp(const FVector2D& V) { return FVector2D(-V.Y, V.X); }   // x east, y south: 90 deg clockwise seen from above
}

FVector2D FBlyskuchStormCell::RainCentre(const FVector2D& UpperRel) const
{
	return Pos + UpperRel.GetSafeNormal() * (bSupercell ? 4200.f : 900.f + Radius * 0.35f);
}

ABlyskuchWeather::ABlyskuchWeather()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);
}

// ============================================================================================ setup
bool ABlyskuchWeather::LoadBase()
{
	TArray<uint8> Bytes;
	const FString Path = FPaths::ProjectContentDir() / TEXT("WorldData/WeatherBase.bin");
	if (!FFileHelper::LoadFileToArray(Bytes, *Path) || Bytes.Num() < 12)
	{
		UE_LOG(LogBlyskuchWeather, Warning, TEXT("no %s"), *Path);
		return false;
	}
	FMemory::Memcpy(&N, Bytes.GetData(), 4);
	FMemory::Memcpy(&Cell, Bytes.GetData() + 4, 4);
	FMemory::Memcpy(&Origin, Bytes.GetData() + 8, 4);
	const int32 NN = N * N;
	if (Bytes.Num() < 12 + 3 * NN * 4)
	{
		return false;
	}
	const float* F = reinterpret_cast<const float*>(Bytes.GetData() + 12);
	Elev.SetNumUninitialized(NN);
	Land.SetNumUninitialized(NN);
	Barrier.SetNumUninitialized(NN);
	FMemory::Memcpy(Elev.GetData(), F, NN * 4);
	FMemory::Memcpy(Land.GetData(), F + NN, NN * 4);
	FMemory::Memcpy(Barrier.GetData(), F + 2 * NN, NN * 4);
	return true;
}

void ABlyskuchWeather::BuildStaticFields()
{
	const int32 NN = N * N;
	for (TArray<float>* A : { &Ts, &Td, &Cape, &Cin, &Lcl, &El, &ZMix, &CuCov, &CuTop, &ColdPool, &Scratch, &SeaBreeze, &OroLift,
		&ElevGx, &ElevGy, &StLowCov, &StLowBase, &StLowTop, &StHiCov, &StHiBase, &StHiTop, &StRain })
	{
		A->SetNumZeroed(NN);
	}
	AirCol.SetNum(NN);
	// sea-breeze front: a band some km inland where the smoothed land fraction is ~0.8
	TArray<float> Ls = Land, Tmp;
	Tmp.SetNumZeroed(NN);
	const int32 Rb = 5;
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		for (int32 y = 0; y < N; ++y)
			for (int32 x = 0; x < N; ++x)
			{
				float S = 0.f;
				int32 C = 0;
				for (int32 k = -Rb; k <= Rb; ++k)
				{
					const int32 xx = FMath::Clamp(x + k, 0, N - 1);
					S += Ls[y * N + xx];
					++C;
				}
				Tmp[y * N + x] = S / C;
			}
		for (int32 y = 0; y < N; ++y)
			for (int32 x = 0; x < N; ++x)
			{
				float S = 0.f;
				int32 C = 0;
				for (int32 k = -Rb; k <= Rb; ++k)
				{
					const int32 yy = FMath::Clamp(y + k, 0, N - 1);
					S += Tmp[yy * N + x];
					++C;
				}
				Ls[y * N + x] = S / C;
			}
	}
	for (int32 y = 0; y < N; ++y)
		for (int32 x = 0; x < N; ++x)
		{
			const int32 i = y * N + x;
			SeaBreeze[i] = Land[i] > 0.6f ? FMath::Exp(-FMath::Square((Ls[i] - 0.8f) / 0.1f)) : 0.f;
			ElevGx[i] = (Elev[y * N + FMath::Min(x + 1, N - 1)] - Elev[y * N + FMath::Max(x - 1, 0)]) / (2.f * Cell);
			ElevGy[i] = (Elev[FMath::Min(y + 1, N - 1) * N + x] - Elev[FMath::Max(y - 1, 0) * N + x]) / (2.f * Cell);
			OroLift[i] = Wind0.X * ElevGx[i] + Wind0.Y * ElevGy[i];   // upslope component of the low-level flow, m/s
		}

	MeanWind = (Wind0 + Wind3 + Wind6) / 3.f;
	Shear06 = Wind6 - Wind0;
	RightMover = MeanWind + RightPerp(Shear06).GetSafeNormal() * 7.5f;
}

void ABlyskuchWeather::ComputeBarrier(const FVector2D& UpwindDir)
{
	// foehn: the highest ground within 30 km upwind above each column (air that crossed it sinks warm and dry)
	const int32 Steps = 60;
	for (int32 y = 0; y < N; ++y)
		for (int32 x = 0; x < N; ++x)
		{
			const FVector2D P(Origin + (x + 0.5f) * Cell, Origin + (y + 0.5f) * Cell);
			const int32 i = y * N + x;
			float Mx = 0.f;
			for (int32 k = 1; k <= Steps; ++k)
			{
				const FVector2D Q = P + UpwindDir * (k * 500.f);
				if (FMath::Abs(Q.X) > MapHalf || FMath::Abs(Q.Y) > MapHalf) break;
				Mx = FMath::Max(Mx, Sample(Elev, Q));
			}
			Barrier[i] = FMath::Max(0.f, Mx - Elev[i]);
		}
}

// ============================================================================================ clock, sun, synoptic
namespace
{
	constexpr float Latitude = 27.f;
	constexpr int32 StartDayOfYear = 152;   // day 1 = 1 June
	const TCHAR* MonthGen[] = { TEXT("January"), TEXT("February"), TEXT("March"), TEXT("April"), TEXT("May"), TEXT("June"),
		TEXT("July"), TEXT("August"), TEXT("September"), TEXT("October"), TEXT("November"), TEXT("December") };
	const float TimeScales[] = { 1.f, 5.f, 20.f, 60.f, 300.f, 1200.f };

	/** unit vector towards the sun in local east / north / up */
	FVector SunVector(double H, float XKm)
	{
		const double Day = StartDayOfYear + FMath::FloorToDouble(H / 24.0);
		const double Solar = FMath::Fmod(H, 24.0) + XKm / 1485.0;   // ~99 km per degree of longitude, 4 min per degree
		const double Decl = FMath::DegreesToRadians(23.44 * FMath::Sin(2.0 * PI * (284.0 + Day) / 365.0));
		const double Ha = FMath::DegreesToRadians(15.0 * (Solar - 12.0));
		const double Lat = FMath::DegreesToRadians(double(Latitude));
		const double E = -FMath::Cos(Decl) * FMath::Sin(Ha);
		const double Nn = FMath::Sin(Decl) * FMath::Cos(Lat) - FMath::Cos(Decl) * FMath::Cos(Ha) * FMath::Sin(Lat);
		const double U = FMath::Sin(Decl) * FMath::Sin(Lat) + FMath::Cos(Decl) * FMath::Cos(Ha) * FMath::Cos(Lat);
		return FVector(E, Nn, U).GetSafeNormal();
	}
}

float ABlyskuchWeather::SolarElevation(double H, float XKm)
{
	return FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(SunVector(H, XKm).Z, -1.0, 1.0)));
}

FString ABlyskuchWeather::GetClockText() const
{
	const float Hd = GetHourOfDay();
	const int32 HH = FMath::FloorToInt(Hd);
	const int32 MM = FMath::Clamp(FMath::FloorToInt((Hd - HH) * 60.f), 0, 59);
	return FString::Printf(TEXT("%02d:%02d"), HH, MM);
}

FString ABlyskuchWeather::GetDateText() const
{
	const int32 Day = GetDay();
	const FDateTime D = FDateTime(2026, 1, 1) + FTimespan::FromDays(StartDayOfYear - 1 + Day - 1);
	return FString::Printf(TEXT("Day %d · %s %d"), Day, MonthGen[D.GetMonth() - 1], D.GetDay());
}

void ABlyskuchWeather::StepTimeScale(int32 Dir)
{
	int32 Idx = 0;
	for (int32 k = 0; k < UE_ARRAY_COUNT(TimeScales); ++k)
	{
		if (TimeScale >= TimeScales[k] - 0.01f) Idx = k;
	}
	SetTimeScale(TimeScales[FMath::Clamp(Idx + Dir, 0, int32(UE_ARRAY_COUNT(TimeScales)) - 1)]);
}

void ABlyskuchWeather::SetTimeScale(float Scale)
{
	TimeScale = FMath::Clamp(Scale, 0.f, 3600.f);
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: time x%.0f"), TimeScale);
}

void ABlyskuchWeather::UpdateSun()
{
	const double H = GetGameHours();
	const FVector S = SunVector(H, 0.f);
	const float SunEl = FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(S.Z, -1.0, 1.0)));
	if (!Sun.IsValid() || bSunLocked)
	{
		return;
	}
	ULightComponent* L = Sun->GetLightComponent();
	// the sun sets into a twilight glow; below -8 deg the same light becomes a dim, blue-white moon opposite to it
	const float SunK = FMath::SmoothStep(-8.f, -1.5f, SunEl);
	FVector Dir;
	float Lux;
	FLinearColor Col;
	if (SunK > 0.f)
	{
		Dir = S;
		Lux = SunLux0 * SunK;
		Col = SunColor0;
	}
	else
	{
		const FVector M = SunVector(H + 12.4, 0.f);   // a full moon rides opposite to the sun
		Dir = M.Z > 0.05 ? M : FVector(0.3, -0.2, 0.93).GetSafeNormal();
		Lux = SunLux0 * 0.035f * (1.f - FMath::SmoothStep(-12.f, -8.f, SunEl));
		Col = FLinearColor(0.72f, 0.8f, 1.f);
	}
	// world axes: x east, y south; the light shines along -Dir
	const FVector Fwd = -FVector(Dir.X, -Dir.Y, Dir.Z);
	Sun->SetActorRotation(Fwd.Rotation());
	if (L)
	{
		L->SetIntensity(Lux);
		L->SetLightColor(Col);
	}
}

void ABlyskuchWeather::UpdateSynoptic()
{
	Syn.Advance(GetGameHours());
	// air masses on a 2.7 km grid over the map, interpolated to the 500 m columns (fronts are ~10 km wide)
	constexpr int32 G = 25;
	TArray<FBlyskuchAir> Grid;
	Grid.SetNum(G * G);
	const float Gs = 2.f * MapHalf / (G - 1);
	for (int32 y = 0; y < G; ++y)
		for (int32 x = 0; x < G; ++x)
		{
			Grid[y * G + x] = Syn.Air(FVector2D((-MapHalf + x * Gs) / 1000.f, (-MapHalf + y * Gs) / 1000.f));
		}
	constexpr int32 NF = offsetof(FBlyskuchAir, Sector) / sizeof(float);
	static_assert(offsetof(FBlyskuchAir, Sector) % sizeof(float) == 0, "air fields are floats");
	for (int32 y = 0; y < N; ++y)
		for (int32 x = 0; x < N; ++x)
		{
			const float fx = FMath::Clamp(((x + 0.5f) * Cell) / Gs, 0.f, G - 1.001f);
			const float fy = FMath::Clamp(((y + 0.5f) * Cell) / Gs, 0.f, G - 1.001f);
			const int32 ix = int32(fx), iy = int32(fy);
			const float u = fx - ix, v = fy - iy;
			const FBlyskuchAir& A = Grid[iy * G + ix];
			const FBlyskuchAir& B = Grid[iy * G + ix + 1];
			const FBlyskuchAir& C = Grid[(iy + 1) * G + ix];
			const FBlyskuchAir& D = Grid[(iy + 1) * G + ix + 1];
			FBlyskuchAir& O = AirCol[y * N + x];
			const float* a = reinterpret_cast<const float*>(&A);
			const float* b = reinterpret_cast<const float*>(&B);
			const float* c = reinterpret_cast<const float*>(&C);
			const float* d = reinterpret_cast<const float*>(&D);
			float* o = reinterpret_cast<float*>(&O);
			for (int32 k = 0; k < NF; ++k)
			{
				o[k] = FMath::Lerp(FMath::Lerp(a[k], b[k], u), FMath::Lerp(c[k], d[k], u), v);
			}
			O.Sector = (u < 0.5f ? (v < 0.5f ? A : C) : (v < 0.5f ? B : D)).Sector;
			const int32 i = y * N + x;
			StLowCov[i] = O.LowCov; StLowBase[i] = O.LowBase; StLowTop[i] = O.LowTop;
			StHiCov[i] = O.HiCov; StHiBase[i] = O.HiBase; StHiTop[i] = O.HiTop;
			StRain[i] = O.Rain;
		}
	// winds over the island from the pressure field and the steering flow
	Syn.Winds(FVector2D::ZeroVector, Wind0, Wind3, Wind6, Wind10);
	MeanWind = (Wind0 + Wind3 + Wind6) / 3.f;
	Shear06 = Wind6 - Wind0;
	RightMover = MeanWind + RightPerp(Shear06).GetSafeNormal() * 7.5f;
	for (int32 i = 0; i < N * N; ++i)
	{
		OroLift[i] = Wind0.X * ElevGx[i] + Wind0.Y * ElevGy[i];
	}
	WindStrength = FMath::Clamp(float(Wind0.Size()) / 7.f, 0.f, 1.5f);
	const float Dir = FMath::RadiansToDegrees(FMath::Atan2(-Wind0.Y, -Wind0.X));
	if (FMath::Abs(FMath::FindDeltaAngleDegrees(Dir, BarrierDirDeg)) > 20.f && Wind0.Size() > 1.0)
	{
		BarrierDirDeg = Dir;
		ComputeBarrier((-Wind0).GetSafeNormal());
	}
}

void ABlyskuchWeather::BeginPlay()
{
	Super::BeginPlay();
	int32 Seed = FMath::Rand();
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchWeatherSeed="), Seed);
	Rng.Initialize(Seed);
	bBoltHold = FParse::Param(FCommandLine::Get(), TEXT("BlyskuchBoltHold"));

	if (!LoadBase())
	{
		SetActorTickEnabled(false);
		return;
	}
	BuildStaticFields();
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		Sun = *It;
		break;
	}
	if (Sun.IsValid())
	{
		if (ULightComponent* L = Sun->GetLightComponent())
		{
			SunLux = SunLux0 = L->Intensity;
			SunColor0 = L->GetLightColor();
		}
	}
	// clock: day 1 starts on 1 June; -BlyskuchSunPitch freezes the sun where the controller put it
	float Day = 1.f, Hour = 11.f;
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchDay="), Day);
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchHour="), Hour);
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchTimeScale="), TimeScale);
	bSunLocked = FCommandLine::Get() && FCString::Stristr(FCommandLine::Get(), TEXT("BlyskuchSunPitch=")) != nullptr;
	float WarpMin = 180.f;
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchWeatherWarp="), WarpMin);
	const double StartAt = (FMath::Max(1.f, Day) - 1.f) * 24.0 + Hour;
	StartHours = StartAt - WarpMin / 60.0;   // the warm-up below runs the clock up to the start time
	Syn.Init(Seed, StartHours);
	FString Scenario;
	if (FParse::Value(FCommandLine::Get(), TEXT("BlyskuchScenario="), Scenario))
	{
		// the situation as it is at the start time (the systems wait during the warm-up, then move on)
		Syn.Advance(StartAt);
		const bool bOk = Syn.SetupScenario(Scenario);
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: scenario %s %s"), *Scenario, bOk ? TEXT("set") : TEXT("unknown"));
	}
	Heating = FMath::Max(0.f, FMath::Sin(FMath::DegreesToRadians(SolarElevation(StartHours))));
	if (bSunLocked && Sun.IsValid())
	{
		Heating = FMath::Max(0.f, FMath::Sin(FMath::DegreesToRadians(-Sun->GetActorRotation().Pitch)));
	}
	UpdateSynoptic();
	UpdateEnvironment(0.f);
	for (int32 i = 0; i < N * N; ++i)
	{
		ComputeColumn(i);
	}
	SetupRendering();
	SetupProducts();

	// pre-simulate so the world starts with the storms (or the calm) the weather of the day brings
	const double T0s = FPlatformTime::Seconds();
	const int32 WarpSteps = FMath::RoundToInt(WarpMin * 60.f / 8.f);
	bWarping = true;
	for (int32 s = 0; s < WarpSteps; ++s)
	{
		Step(8.f, false);
	}
	bWarping = false;
	UpdateSun();
	Rasterize();
	Upload();
	if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchWeatherDump")))
	{
		// N*N float32 fields for Tools/weather tuning: cape cin lcl el ts td coldpool orolift seabreeze cucov
		TArray<uint8> Out;
		for (const TArray<float>* F : { &Cape, &Cin, &Lcl, &El, &Ts, &Td, &ColdPool, &OroLift, &SeaBreeze, &CuCov })
		{
			Out.Append(reinterpret_cast<const uint8*>(F->GetData()), F->Num() * 4);
		}
		FFileHelper::SaveArrayToFile(Out, *(FPaths::ProjectSavedDir() / TEXT("weather_dump.bin")));
	}
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: warped %.0f min in %.2f s, %d storms, %d anvil puffs, heating %.2f, right mover %s m/s"),
		WarpMin, FPlatformTime::Seconds() - T0s, Cells.Num(), Puffs.Num(), Heating, *RightMover.ToString());
	const FBlyskuchConditions Cn = GetConditions(FVector::ZeroVector);
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: %s %s, %s, %s; wind0 %s w6 %s shear %.0f m/s, %d systems"), *GetDateText(), *GetClockText(),
		*Cn.Sky, *Cn.Synopsis, *Wind0.ToString(), *Wind6.ToString(), Shear06.Size(), Syn.GetCyclones().Num());
}

void ABlyskuchWeather::SetupRendering()
{
	auto MakeTex = [this]()
	{
		UTexture2D* T = UTexture2D::CreateTransient(R, R, PF_FloatRGBA);
		T->SRGB = false;
		T->Filter = TF_Bilinear;
		T->AddressX = TA_Clamp;
		T->AddressY = TA_Clamp;
		T->CompressionSettings = TC_HDR;
		T->UpdateResource();
		return T;
	};
	TexA = MakeTex();
	TexB = MakeTex();
	TexC = MakeTex();
	MapA.SetNumZeroed(R * R);
	MapB.SetNumZeroed(R * R);
	MapC.SetNumZeroed(R * R);
	SatCov.SetNumZeroed(R * R);
	SatTop.SetNumZeroed(R * R);
	RainMap.SetNumZeroed(R * R);
	HailMap.SetNumZeroed(R * R);
	BigMap.SetNumZeroed(R * R);
	Wet.SetNumZeroed(R * R);
	WetPacked.SetNumZeroed(R * R);

	UMaterialInterface* CloudMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Weather/M_StormClouds.M_StormClouds"));
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (UVolumetricCloudComponent* C = It->FindComponentByClass<UVolumetricCloudComponent>())
		{
			Clouds = C;
			break;
		}
	}
	if (Clouds.IsValid() && CloudMat)
	{
		CloudMID = UMaterialInstanceDynamic::Create(CloudMat, this);
		CloudMID->SetTextureParameterValue(TEXT("WeatherA"), TexA);
		CloudMID->SetTextureParameterValue(TEXT("WeatherB"), TexB);
		CloudMID->SetTextureParameterValue(TEXT("WeatherC"), TexC);
		TryApplyClouds();
	}
	else
	{
		UE_LOG(LogBlyskuchWeather, Warning, TEXT("weather: no volumetric cloud (%d) or material (%d)"), Clouds.IsValid(), CloudMat != nullptr);
	}
	for (TActorIterator<ASkyLight> It(GetWorld()); It; ++It)
	{
		if (USkyLightComponent* S = It->GetLightComponent())
		{
			S->SetRealTimeCapture(true);   // overcast storm skies darken the ambient light
			SkyLightC = S;
			SkyBase = S->Intensity;
			SkyColorBase = S->GetLightColor();
		}
	}

	if (UMaterialInterface* BoltMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Weather/M_Lightning.M_Lightning")))
	{
		BoltMID = UMaterialInstanceDynamic::Create(BoltMat, this);
	}
	BoltMesh = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Bolts"));
	BoltMesh->SetupAttachment(RootComponent);
	BoltMesh->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cylinder.Cylinder")));
	BoltMesh->SetMaterial(0, BoltMID);
	BoltMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	BoltMesh->SetCastShadow(false);
	BoltMesh->SetNumCustomDataFloats(1);
	BoltMesh->SetMobility(EComponentMobility::Movable);
	BoltMesh->bAffectDistanceFieldLighting = false;
	BoltMesh->RegisterComponent();

	FlashLight = NewObject<UPointLightComponent>(this, TEXT("Flash"));
	FlashLight->SetupAttachment(RootComponent);
	FlashLight->SetMobility(EComponentMobility::Movable);
	FlashLight->SetIntensityUnits(ELightUnits::Candelas);
	FlashLight->SetIntensity(0.f);
	FlashLight->SetAttenuationRadius(2500000.f);
	FlashLight->SetCastShadows(false);
	FlashLight->SetLightColor(FLinearColor(0.78f, 0.84f, 1.f));
	FlashLight->SetVisibility(false);
	FlashLight->RegisterComponent();

	auto Snd = [](const TCHAR* Name) { return LoadObject<USoundBase>(nullptr, *FString::Printf(TEXT("/Game/Audio/%s.%s"), Name, Name)); };
	if (USoundBase* S = Snd(TEXT("S_ThunderStrike"))) ThunderNear.Add(S);
	if (USoundBase* S = Snd(TEXT("S_ThunderDistant_01"))) ThunderFar.Add(S);
	if (USoundBase* S = Snd(TEXT("S_ThunderDistant_02"))) ThunderFar.Add(S);
	if (USoundBase* S = Snd(TEXT("S_RainLoop")))
	{
		RainAudio = UGameplayStatics::CreateSound2D(this, S, 0.f, 1.f, 0.f, nullptr, false, false);
	}
	if (USoundBase* S = Snd(TEXT("S_HailLoop")))
	{
		HailAudio = UGameplayStatics::CreateSound2D(this, S, 0.f, 1.f, 0.f, nullptr, false, false);
	}
	SetupPrecipitation();
}

void ABlyskuchWeather::SetupPrecipitation()
{
	UStaticMesh* Drops = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Weather/SM_RainDrops.SM_RainDrops"));
	UStaticMesh* Stones = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Weather/SM_HailStones.SM_HailStones"));
	UMaterialInterface* RainMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Weather/M_Rain.M_Rain"));
	UMaterialInterface* HailMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Weather/M_Hail.M_Hail"));
	UMaterialInterface* SplashMat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Weather/M_Splash.M_Splash"));
	auto Layer = [this](UStaticMesh* Mesh, UMaterialInterface* Mat, const FName Name, UMaterialInstanceDynamic*& OutMID) -> UStaticMeshComponent*
	{
		if (!Mesh || !Mat)
		{
			return nullptr;
		}
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, Name);
		C->SetupAttachment(RootComponent);
		C->SetUsingAbsoluteLocation(true);
		C->SetUsingAbsoluteRotation(true);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		OutMID = UMaterialInstanceDynamic::Create(Mat, this);
		C->SetMaterial(0, OutMID);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting = false;
		C->bReceivesDecals = false;
		C->SetVisibleInRayTracing(false);
		C->SetBoundsScale(2.f);   // the vertex shader moves every quad inside a box around the camera
		C->SetVisibility(false);
		C->RegisterComponent();
		return C;
	};
	// three nested boxes: a dense near layer of individually visible streaks, then thinner far layers that read as a veil
	const float Boxes[3] = { 8.f, 24.f, 70.f };
	const float Opac[3] = { 0.55f, 0.38f, 0.26f };
	for (int32 k = 0; k < 3; ++k)
	{
		UMaterialInstanceDynamic* M = nullptr;
		if (UStaticMeshComponent* C = Layer(Drops, RainMat, FName(*FString::Printf(TEXT("Rain%d"), k)), M))
		{
			M->SetScalarParameterValue(TEXT("Box"), Boxes[k]);
			M->SetScalarParameterValue(TEXT("Opacity"), Opac[k]);
			C->SetTranslucentSortPriority(3 - k);
			RainLayers.Add(C);
			RainMIDs.Add(M);
		}
	}
	UMaterialInstanceDynamic* M = nullptr;
	HailLayer = Layer(Stones, HailMat, TEXT("Hail"), M);
	HailMID = M;
	if (HailMID)
	{
		HailMID->SetScalarParameterValue(TEXT("Box"), 22.f);
	}
	M = nullptr;
	SplashLayer = Layer(Drops, SplashMat, TEXT("Splash"), M);
	SplashMID = M;
	if (SplashMID)
	{
		SplashMID->SetScalarParameterValue(TEXT("Box"), 9.f);
	}

	StormGrade = NewObject<UPostProcessComponent>(this, TEXT("StormGrade"));
	StormGrade->SetupAttachment(RootComponent);
	StormGrade->bUnbound = true;
	StormGrade->BlendWeight = 0.f;
	StormGrade->Settings.bOverride_ColorSaturation = true;
	StormGrade->Settings.ColorSaturation = FVector4(0.42f, 0.42f, 0.42f, 1.f);
	StormGrade->Settings.bOverride_WhiteTemp = true;
	StormGrade->Settings.WhiteTemp = 9200.f;
	StormGrade->RegisterComponent();

	WetRT = LoadObject<UTextureRenderTarget2D>(nullptr, TEXT("/Game/Weather/RT_Wetness.RT_Wetness"));
	if (WetRT)
	{
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: wet RT %dx%d format %d clear %s"), WetRT->SizeX, WetRT->SizeY, int32(WetRT->RenderTargetFormat), *WetRT->ClearColor.ToString());
		WetRT->ClearColor = FLinearColor::Transparent;
		WetRT->UpdateResourceImmediate(true);
	}
	// storm clouds shade the ground: the sun is blocked under the anvil and the rain core
	if (Sun.IsValid())
	{
		if (UDirectionalLightComponent* DL = Cast<UDirectionalLightComponent>(Sun->GetLightComponent()))
		{
			DL->bCastCloudShadows = true;
			DL->CloudShadowStrength = 1.f;
			DL->CloudShadowOnSurfaceStrength = 1.f;
			DL->CloudShadowOnAtmosphereStrength = 1.f;
			DL->CloudShadowExtent = 60.f;
			DL->MarkRenderStateDirty();
		}
	}
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (UExponentialHeightFogComponent* F = It->FindComponentByClass<UExponentialHeightFogComponent>())
		{
			Fog = F;
			FogBase = F->FogDensity;
			FogInscBase = F->FogInscatteringLuminance;
			FogSkyBase = F->SkyAtmosphereAmbientContributionColorScale;
			FogDirBase = F->DirectionalInscatteringLuminance;
			break;
		}
	}
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		if (USkyAtmosphereComponent* A = It->FindComponentByClass<USkyAtmosphereComponent>())
		{
			Atmo = A;
			AtmoLumBase = A->SkyAndAerialPerspectiveLuminanceFactor;
			AtmoAPBase = A->AerialPespectiveViewDistanceScale;
			break;
		}
	}
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: precipitation %d rain layers, hail %d, splash %d, wet RT %d, fog %.4f"),
		RainLayers.Num(), HailLayer != nullptr, SplashLayer != nullptr, WetRT != nullptr, FogBase);
}

bool ABlyskuchWeather::TryApplyClouds()
{
	if (bCloudsApplied || !CloudMID || !Clouds.IsValid())
	{
		return bCloudsApplied;
	}
	// a material without the volumetric-cloud usage flag is swapped for the default surface material,
	// which the cloud renderer asserts on
	UMaterial* Base = CloudMID->GetMaterial();
	if (!Base || Base->MaterialDomain != MD_Volume || !Base->GetUsageByFlag(MATUSAGE_VolumetricCloud))
	{
		if (!bCloudErrorLogged)
		{
			bCloudErrorLogged = true;
			UE_LOG(LogBlyskuchWeather, Warning, TEXT("weather: M_StormClouds is not a volumetric cloud material, keeping the default clouds"));
		}
		return false;
	}
	Clouds->SetMaterial(CloudMID);
	Clouds->SetLayerBottomAltitude(0.f);
	Clouds->SetLayerHeight(16.f);
	Clouds->SetTracingMaxDistance(70.f);
	Clouds->SetShadowTracingDistance(16.f);
	Clouds->SetViewSampleCountScale(4.f);
	Clouds->SetShadowViewSampleCountScale(2.f);
	Clouds->SetReflectionViewSampleCountScale(1.f);
	Clouds->SetSkyLightCloudBottomOcclusion(0.95f);
	bCloudsApplied = true;
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: storm clouds on after %.1f s"), MotionTime);
	return true;
}

// ============================================================================================ environment
float ABlyskuchWeather::FreeT(float Z, float T0c) const
{
	return T0c - Lapse * FMath::Min(Z, ZTrop);
}

float ABlyskuchWeather::StormPotential(int32 i) const
{
	const FBlyskuchAir& A = AirCol[i];
	return FMath::Clamp(A.ConvForced + A.ConvDay * Heating * 1.25f, 0.f, 1.f);
}

float ABlyskuchWeather::Sample(const TArray<float>& F, const FVector2D& P) const
{
	const float fx = FMath::Clamp((P.X - Origin) / Cell - 0.5f, 0.f, N - 1.001f);
	const float fy = FMath::Clamp((P.Y - Origin) / Cell - 0.5f, 0.f, N - 1.001f);
	const int32 x = int32(fx), y = int32(fy);
	const float u = fx - x, v = fy - y;
	const int32 i = y * N + x;
	return FMath::Lerp(FMath::Lerp(F[i], F[i + 1], u), FMath::Lerp(F[i + N], F[i + N + 1], u), v);
}

void ABlyskuchWeather::UpdateEnvironment(float DtEvolve)
{
	const float SunElev = (bSunLocked && Sun.IsValid()) ? -Sun->GetActorRotation().Pitch : SolarElevation(GetGameHours());
	const float Target = FMath::Max(0.f, FMath::Sin(FMath::DegreesToRadians(SunElev)));
	Heating += (Target - Heating) * FMath::Min(1.f, DtEvolve / 2400.f);
	const int32 NN = N * N;
	const float Foehn = FMath::Min(WindStrength, 1.f);
	for (int32 i = 0; i < NN; ++i)
	{
		const FBlyskuchAir& A = AirCol[i];
		const float L = Land[i];
		// overcast cuts the sunshine: little heating under a warm-front shield
		const float H = Heating * FMath::Clamp(1.f - 0.75f * A.LowCov - 0.35f * A.HiCov, 0.12f, 1.f);
		// land: sun heating, 6.5 K/km with height, foehn: air that crossed the ridge sinks dry-adiabatically
		const float B = Barrier[i] * Foehn;
		const float LandT = A.SurfNight + A.SurfAmp * H - 6.5e-3f * Elev[i] + 3.5e-3f * B;
		const float LandTd = FMath::Max(2.f, A.Td - 1.5e-3f * Elev[i] - 7e-3f * B);
		// steady rain cools the air towards the wet-bulb temperature
		const float WetBulb = FMath::Clamp(A.Rain / 3.f, 0.f, 1.f);
		Ts[i] = FMath::Lerp(FMath::Lerp(A.SeaT, LandT, L), FMath::Lerp(A.SeaTd, LandTd, L), 0.45f * WetBulb);
		Td[i] = FMath::Min(FMath::Lerp(A.SeaTd, LandTd, L), Ts[i]);
	}
	// thermodynamic columns: a real-time budget so fast-forward stays smooth
	const float StepsPerReal = FMath::Max(1.f, TimeScale / FMath::Max(DtEvolve, 0.25f));
	const int32 Cols = bWarping ? ColumnsPerStep : FMath::Clamp(int32(20000.f / StepsPerReal), 128, ColumnsPerStep);
	for (int32 k = 0; k < Cols; ++k)
	{
		ComputeColumn(ColumnCursor);
		ColumnCursor = (ColumnCursor + 1) % NN;
	}
}

void ABlyskuchWeather::ComputeColumn(int32 i)
{
	const FBlyskuchAir& A = AirCol[i];
	const float T0c = A.FreeT0;
	const float CapC = A.Cap;
	const float Zs = Elev[i];
	const float CP = ColdPool[i];
	const float T = Ts[i] - CP;
	const float D = FMath::Min(Td[i] - 0.3f * CP, T);
	const float Fz = FreeT(Zs, T0c);
	// mixed layer: dry adiabat from the surface until it meets the free atmosphere, capped by an inversion
	const float Zm = Zs + FMath::Clamp((T - Fz) / (9.8e-3f - Lapse), 50.f, 4000.f);
	const float Jump = (T - 9.8e-3f * (Zm - Zs)) - FreeT(Zm, T0c);
	auto Env = [&](float Z)
	{
		if (Z <= Zm)
		{
			return T - 9.8e-3f * (Z - Zs);
		}
		const float U = Z - Zm;
		return FreeT(Z, T0c) + CapC * (1.f - FMath::Exp(-U / 120.f)) * FMath::Exp(-U / 700.f) + Jump * FMath::Exp(-U / 150.f);
	};
	// lift a parcel from Z0 (temperature Tp0, dew point Dp0): LCL, CIN below the level of free convection, CAPE, EL
	auto Parcel = [&](float Z0, float Tp0, float Dp0, float& OutCape, float& OutCin, float& OutLcl, float& OutEl, bool& bOutLfc)
	{
		const float Zl = Z0 + 125.f * FMath::Max(Tp0 - Dp0, 0.f);
		float Tp = Tp0, Z = Z0, CapeA = 0.f, CinA = 0.f, ElZ = Zl;
		bool bLfc = false;
		constexpr float Dz = 250.f;
		while (Z < 16000.f)
		{
			const float Zn = Z + Dz;
			if (Zn <= Zl)
			{
				Tp -= 9.8e-3f * Dz;
			}
			else if (Z >= Zl)
			{
				Tp -= MoistLapse(Tp, Z) * Dz;
			}
			else
			{
				Tp -= 9.8e-3f * (Zl - Z);
				Tp -= MoistLapse(Tp, Zl) * (Zn - Zl);
			}
			Z = Zn;
			const float Te = Env(Z);
			const float B = Grav * (Tp + 0.5f - Te) / (Te + 273.15f);   // +0.5 K thermal excess
			if (!bLfc)
			{
				if (Z >= Zl && B > 0.f) bLfc = true;
				else if (B < 0.f) CinA -= B * Dz;
				if (CinA > 600.f) break;
			}
			if (bLfc)
			{
				if (B > 0.f)
				{
					CapeA += B * Dz;
					ElZ = Z;
				}
				else if (Z - ElZ > 2000.f)
				{
					break;
				}
			}
		}
		OutCape = CapeA;
		OutCin = CinA;
		OutLcl = Zl;
		OutEl = bLfc ? ElZ : Zl;
		bOutLfc = bLfc;
	};
	float CapeA, CinA, Zl, ElZ;
	bool bLfc;
	Parcel(Zs, T, D, CapeA, CinA, Zl, ElZ, bLfc);
	// at night the surface air is too cool to rise, but the residual layer above it can still be lifted by a front:
	// elevated storms with a high base
	const float Ze = FMath::Max(Zs + 900.f, Zm + 150.f);
	const float Te = Env(Ze);
	float CapeE, CinE, ZlE, ElE;
	bool bLfcE;
	Parcel(Ze, Te, Te - A.ElevDep, CapeE, CinE, ZlE, ElE, bLfcE);
	const float SurfZl = Zl;
	if (CapeE - 2.f * CinE > CapeA - 2.f * CinA + 100.f)
	{
		CapeA = CapeE; CinA = CinE; Zl = ZlE; ElZ = ElE; bLfc = bLfcE;
	}
	Cape[i] = CapeA;
	Cin[i] = CinA;
	Lcl[i] = Zl;
	El[i] = bLfc ? ElZ : Zl;
	ZMix[i] = Zm;
	// fair-weather cumulus where thermals reach the condensation level
	const float Reach = Zm + 300.f - SurfZl;
	float Cov = FMath::Clamp(Reach / 700.f, 0.f, 1.f) * (0.18f + 0.42f * Heating * Land[i]);
	if (Land[i] < 0.5f) Cov *= 0.5f;
	if (CinA > 150.f) Cov *= 0.5f;
	Cov *= FMath::Clamp(1.f - CP / 3.f, 0.f, 1.f);
	Cov *= 1.f - 0.8f * A.Subsidence;
	Cov *= 1.f - 0.6f * FMath::Max(A.LowCov, 0.5f * A.HiCov);   // no sun under the shield, no thermals
	CuCov[i] = Cov;
	// the trade inversion flattens the cumulus where the synoptic situation allows no deep convection
	const float Grow = (CapeA > 0.f ? FMath::Min(2600.f, CapeA * 0.8f) * FMath::Clamp(1.f - CinA / 100.f, 0.f, 1.f) : 0.f)
		* FMath::Lerp(0.3f, 1.f, FMath::SmoothStep(0.05f, 0.4f, StormPotential(i)));
	CuTop[i] = FMath::Min(SurfZl + 450.f + Grow, FMath::Max(El[i], SurfZl + 450.f));
}

void ABlyskuchWeather::UpdateColdPool(float Dt)
{
	// outflow spreads as a density current and recovers under the sun / over the sea
	const float Dc = 6000.f;
	const float K = Dc * Dt / (Cell * Cell);
	const float Rec = Dt / (3600.f + 3600.f * (1.f - Heating));
	for (int32 y = 0; y < N; ++y)
		for (int32 x = 0; x < N; ++x)
		{
			const int32 i = y * N + x;
			const float C = ColdPool[i];
			const float Lap = ColdPool[y * N + FMath::Max(x - 1, 0)] + ColdPool[y * N + FMath::Min(x + 1, N - 1)]
				+ ColdPool[FMath::Max(y - 1, 0) * N + x] + ColdPool[FMath::Min(y + 1, N - 1) * N + x] - 4.f * C;
			Scratch[i] = FMath::Max(0.f, C + K * Lap - C * Rec);
		}
	Swap(ColdPool, Scratch);
}

void ABlyskuchWeather::TriggerCells(float Dt)
{
	constexpr int32 MaxCells = 22;
	constexpr int32 Probes = 400;
	if (Cells.Num() >= MaxCells)
	{
		return;
	}
	const int32 NN = N * N;
	const float Scale = float(NN) / Probes;
	const int32 Epoch = int32(SimTime / 1800.f);
	for (int32 k = 0; k < Probes; ++k)
	{
		const int32 i = Rng.RandRange(0, NN - 1);
		const float Forced = AirCol[i].Lift;
		// over the sea only fronts and tropical bands start storms
		if (Cape[i] < 500.f || ColdPool[i] > 1.f || (Land[i] < 0.3f && Forced < 1.f))
		{
			continue;
		}
		// the synoptic situation decides whether deep convection is possible at all: under the trade-wind / subtropical
		// high regime (and ahead of a warm front) the subsidence inversion and the dry air above it stop every updraft at
		// a few km, so a hot afternoon gives fair-weather cumulus, not thunderstorms; storms need a warm sector, a front or
		// a tropical disturbance (the same potential the regional radar and satellite use)
		const float Pot = StormPotential(i);
		if (Pot < 0.08f)
		{
			continue;
		}
		const int32 x = i % N, y = i / N;
		const float Gx = (ColdPool[y * N + FMath::Min(x + 1, N - 1)] - ColdPool[y * N + FMath::Max(x - 1, 0)]) / (2.f * Cell);
		const float Gy = (ColdPool[FMath::Min(y + 1, N - 1) * N + x] - ColdPool[FMath::Max(y - 1, 0) * N + x]) / (2.f * Cell);
		const float GustLift = 600.f * FMath::Sqrt(Gx * Gx + Gy * Gy);   // K/km -> m/s
		const float Thermal = 0.9f * Hash(i / 7, Epoch) * Heating;
		const float Lift = FMath::Max(0.f, OroLift[i] + SeaBreeze[i] * Heating * 1.4f + GustLift + Thermal + Forced);
		const float CinCap = 25.f * Lift * Lift + 8.f * Lift + 6.f;   // inhibition the lift can overcome, J/kg
		if (Cin[i] > CinCap)
		{
			continue;
		}
		const float Rate = FMath::Clamp((CinCap - Cin[i]) / 40.f, 0.f, 1.f) * FMath::Clamp((Cape[i] - 500.f) / 1500.f, 0.f, 1.f)
			* FMath::SmoothStep(0.08f, 0.45f, Pot) / (3600.f * 25.f);
		if (Rng.FRand() > Rate * Dt * Scale)
		{
			continue;
		}
		const FVector2D P(Origin + (x + 0.5f) * Cell + Rng.FRandRange(-250.f, 250.f), Origin + (y + 0.5f) * Cell + Rng.FRandRange(-250.f, 250.f));
		bool bFree = true;
		// a front lifts a whole line: cells form close together (a squall line), elsewhere they keep their distance
		const float Spacing = Forced > 1.5f ? 5500.f : 9000.f;
		for (const FBlyskuchStormCell& C : Cells)
		{
			if (FVector2D::Distance(C.Pos, P) < Spacing)
			{
				bFree = false;
				break;
			}
		}
		if (!bFree)
		{
			continue;
		}
		FBlyskuchStormCell C;
		C.Id = NextId++;
		C.Pos = P;
		C.Vel = MeanWind;
		C.Base = Lcl[i];
		C.Top = Lcl[i] + 600.f;
		C.W = 3.f;
		Cells.Add(C);
		if (Cells.Num() >= MaxCells)
		{
			return;
		}
	}
}

void ABlyskuchWeather::UpdateCells(float DtMotion, float Dt)
{
	const float Shear = Shear06.Size();
	for (int32 c = Cells.Num() - 1; c >= 0; --c)
	{
		FBlyskuchStormCell& C = Cells[c];
		C.Age += Dt;
		const float CapeH = Sample(Cape, C.Pos);
		const float ElH = Sample(El, C.Pos);
		const float LclH = Sample(Lcl, C.Pos);
		const float CP = Sample(ColdPool, C.Pos);
		const float TdH = Sample(Td, C.Pos);

		if (!C.bSupercell && Shear >= 18.f && C.W > 18.f && C.Age > 900.f)
		{
			C.bSupercell = true;
		}
		float DecayRate = 0.f;
		if (CapeH < 400.f) DecayRate += 1.f / 900.f;
		if (!C.bSupercell)
		{
			if (CP > 2.5f) DecayRate += (CP - 2.5f) / 2700.f;   // its own outflow undercuts the updraft
			if (C.Age > 2700.f) DecayRate += 1.f / 1500.f;
		}
		else if (C.Age > 3.f * 3600.f)
		{
			DecayRate += 1.f / 1800.f;
		}
		C.Decay = FMath::Clamp(C.Decay + DecayRate * Dt, 0.f, 1.f);

		const float WMax = 0.45f * FMath::Sqrt(2.f * FMath::Max(CapeH, 0.f)) * (C.bSupercell ? 1.1f : 1.f);
		const float WT = WMax * (1.f - C.Decay);
		C.W += (WT - C.W) * FMath::Min(1.f, Dt / 420.f);

		const float TopT = FMath::Max(LclH + 500.f, ElH + C.W * 35.f);
		if (C.Decay < 0.5f && C.W > 4.f && C.Top < TopT)
		{
			C.Top = FMath::Min(TopT, C.Top + 0.5f * C.W * Dt);
		}
		else if (C.Decay >= 0.5f)
		{
			C.Top -= (C.Top - (C.Base + 1500.f)) * Dt / 2400.f;
		}
		C.Base += (LclH - C.Base) * FMath::Min(1.f, Dt / 600.f);
		const float RadT = (C.bSupercell ? 3800.f : 2300.f) * FMath::Clamp(C.W / 25.f, 0.5f, 1.2f);
		C.Radius += (RadT - C.Radius) * FMath::Min(1.f, Dt / 900.f);

		const float RainT = C.Age > 600.f ? 2.4f * C.W * FMath::Clamp(TdH / 20.f, 0.4f, 1.1f) : 0.f;
		C.Rain += (RainT - C.Rain) * FMath::Min(1.f, Dt / (RainT > C.Rain ? 600.f : 1500.f));
		C.Hail = C.W > 18.f ? (C.W - 14.f) * 0.22f : 0.f;
		if (C.bSupercell)
		{
			C.Rotation += (FMath::Min(1.f, Shear / 30.f) * (1.f - C.Decay) - C.Rotation) * FMath::Min(1.f, Dt / 900.f);
		}
		const float H = (C.Top - Sample(Elev, C.Pos)) / 1000.f;
		C.FlashRate = (C.Age > 700.f && C.W > 8.f && C.Top > 7000.f)
			? FMath::Min(30.f, 3.44e-5f * FMath::Pow(H, 4.9f) * FMath::Clamp((C.W - 8.f) / 12.f, 0.f, 1.f)) : 0.f;

		const FVector2D VT = C.bSupercell ? RightMover : MeanWind;
		C.Vel += (VT - C.Vel) * FMath::Min(1.f, Dt / 600.f);
		C.Pos += C.Vel * DtMotion;

		// rain-cooled outflow under the precipitation core
		if (C.Rain > 1.f)
		{
			const FVector2D RC = C.RainCentre(Wind10 - C.Vel);
			const float Amount = C.Rain * 1.2e-4f * Dt;
			const float Sig = 1500.f + (C.bSupercell ? 800.f : 0.f);
			const int32 cx = FMath::FloorToInt((RC.X - Origin) / Cell), cy = FMath::FloorToInt((RC.Y - Origin) / Cell);
			const int32 Rr = FMath::CeilToInt(3.f * Sig / Cell);
			for (int32 y = FMath::Max(cy - Rr, 0); y <= FMath::Min(cy + Rr, N - 1); ++y)
				for (int32 x = FMath::Max(cx - Rr, 0); x <= FMath::Min(cx + Rr, N - 1); ++x)
				{
					const FVector2D P(Origin + (x + 0.5f) * Cell, Origin + (y + 0.5f) * Cell);
					const float G = FMath::Exp(-FVector2D::DistSquared(P, RC) / (2.f * Sig * Sig));
					float& V = ColdPool[y * N + x];
					V = FMath::Min(9.f, V + Amount * G);
				}
		}
		// anvil: cirrus blown off the top downstream
		C.AnvilTimer += Dt;
		if (C.AnvilTimer >= 120.f)
		{
			C.AnvilTimer = 0.f;
			if (C.Top > 7000.f && C.W > 8.f)
			{
				FBlyskuchAnvilPuff A;
				A.Pos = C.Pos;
				A.Radius = C.Radius * 1.5f;
				A.Density = FMath::Clamp(C.W / 22.f, 0.3f, 1.f);
				A.Top = FMath::Min(C.Top, ElH + 300.f);
				A.Base = FMath::Max(6500.f, A.Top - 2600.f - 600.f * A.Density);
				A.Life = 5400.f * (0.6f + 0.4f * A.Density);
				Puffs.Add(A);
			}
		}
		const bool bOut = FMath::Abs(C.Pos.X) > MapHalf + 4000.f || FMath::Abs(C.Pos.Y) > MapHalf + 4000.f;
		if (bOut || (C.Decay >= 1.f && C.W < 1.5f && C.Rain < 1.f))
		{
			Cells.RemoveAt(c);
		}
	}
}

void ABlyskuchWeather::UpdateAnvils(float DtMotion, float Dt)
{
	for (int32 k = Puffs.Num() - 1; k >= 0; --k)
	{
		FBlyskuchAnvilPuff& A = Puffs[k];
		A.Age += Dt;
		A.Pos += Wind10 * 0.85f * DtMotion;
		A.Radius += 2.2f * FMath::Exp(-A.Age / 2400.f) * Dt;
		if (A.Age >= A.Life)
		{
			Puffs.RemoveAt(k);
		}
	}
	while (Puffs.Num() > 260)
	{
		Puffs.RemoveAt(0);
	}
}

void ABlyskuchWeather::Step(float Dt, bool bRender)
{
	SimTime += Dt;
	MotionTime = FMath::Fmod(MotionTime + Dt, 100000.f);
	SynTimer += Dt;
	const double Now = FPlatformTime::Seconds();
	// the synoptic picture (fronts move ~1 km/min) every game minute, at most 5 times per real second
	if (SynTimer >= 60.0 && (bWarping || Now - SynRealLast > 0.2))
	{
		SynTimer = 0.0;
		SynRealLast = Now;
		UpdateSynoptic();
	}
	UpdateEnvironment(Dt);
	UpdateColdPool(Dt);
	TriggerCells(Dt);
	UpdateCells(Dt, Dt);
	UpdateAnvils(Dt, Dt);
	const FVector2D CloudWind = (Wind3 + Wind6) * 0.5f;
	Drift.X = FMath::Fmod(Drift.X + CloudWind.X * Dt, 132000.f);
	Drift.Y = FMath::Fmod(Drift.Y + CloudWind.Y * Dt, 132000.f);
	Drift.Z = FMath::Fmod(Drift.Z + 3.f * Dt, 132000.f);
	StratDrift += Wind3 * Dt;
	if (!bRender)
	{
		RasterTimer += Dt;
		if (RasterTimer >= 60.f)
		{
			RasterTimer = 0.f;
			Rasterize();   // pre-simulation: keep the rain map current so the ground gets wet where storms passed
		}
	}
	UpdateWetness(Dt);
}

// ============================================================================================ wet ground
void ABlyskuchWeather::UpdateWetness(float Dt)
{
	if (Wet.Num() != R * R || RainMap.Num() != R * R || HailMap.Num() != R * R)
	{
		return;
	}
	// water film ~0.3 mm fills in minutes and evaporates in ~half an hour of sun; puddles (~8 mm) fill from runoff once the
	// rain beats infiltration and last for hours; hail lies until rain and the warm ground melt it
	const float Evap = (0.12f + 0.55f * Heating) / 3600.f;   // mm/s
	const float Drain = 1.0f / 3600.f;
	for (int32 i = 0; i < R * R; ++i)
	{
		FLinearColor& W = Wet[i];
		const float Rain = RainMap[i];
		const float RainS = Rain / 3600.f;
		W.R = FMath::Clamp(W.R + (RainS - (Rain > 0.2f ? 0.f : Evap)) * Dt / 0.3f, 0.f, 1.f);
		if (W.G < 1.f)
		{
			W.G = FMath::Clamp(W.G + (FMath::Max(0.f, Rain - 3.f) * 1.5f / 3600.f - (Rain > 0.2f ? 0.f : Evap + Drain)) * Dt / 8.f, 0.f, 1.f);
		}
		// above 1: floodwater in the low ground where the runoff of the slopes collects; it builds over a long downpour and
		// drains away over hours. The materials read how deep each spot floods from T_WorldFlood.
		if (W.G >= 0.999f)
		{
			W.G = FMath::Clamp(W.G + (FMath::Max(0.f, Rain - 12.f) / 3600.f / 18.f - (Rain > 5.f ? 0.f : 0.45f / 3600.f)) * Dt, 0.99f, 3.f);
		}
		W.B = FMath::Clamp(Rain / 40.f, 0.f, 1.f);
		const float Hail = HailMap[i];
		// hail melts all the time on the warm ground (summer, ~10-20 min) and faster in the rain that follows it: only a
		// heavy hail shaft leaves a white cover, and it is gone soon after the storm
		const float Melt = (1.5f + Rain / 15.f + 2.f * Heating) / 2400.f;
		W.A = FMath::Clamp(W.A + (FMath::Clamp((Hail - 0.8f) / 2.5f, 0.f, 1.f) / 400.f - Melt) * Dt, 0.f, 1.f);
		if (W.A > 0.f) W.R = FMath::Max(W.R, W.A);
	}
}

void ABlyskuchWeather::UploadWetness()
{
	if (!WetRT || Wet.Num() != R * R)
	{
		return;
	}
	FTextureRenderTargetResource* Res = WetRT->GameThread_GetRenderTargetResource();
	if (!Res)
	{
		return;
	}
	for (int32 i = 0; i < R * R; ++i)
	{
		WetPacked[i] = FFloat16Color(Wet[i]);
	}
	if (!bWetUploaded || WetLogCount < 3)
	{
		++WetLogCount;
		FLinearColor Mx(0, 0, 0, 0), Mean(0, 0, 0, 0);
		for (const FLinearColor& W : Wet)
		{
			Mx.R = FMath::Max(Mx.R, W.R); Mx.G = FMath::Max(Mx.G, W.G); Mx.B = FMath::Max(Mx.B, W.B); Mx.A = FMath::Max(Mx.A, W.A);
			Mean += W / float(R * R);
		}
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: wet upload max %s mean %s"), *Mx.ToString(), *Mean.ToString());
	}
	TArray<FFloat16Color> Data = WetPacked;
	const uint32 Size = R;
	ENQUEUE_RENDER_COMMAND(BlyskuchWetUpload)([Res, Size, Data = MoveTemp(Data)](FRHICommandListImmediate& RHICmdList)
	{
		FRHITexture* Tex = Res->GetRenderTargetTexture();
		if (!Tex)
		{
			return;
		}
		const FUpdateTextureRegion2D Region(0, 0, 0, 0, Size, Size);
		RHICmdList.UpdateTexture2D(Tex, 0, Region, Size * sizeof(FFloat16Color), reinterpret_cast<const uint8*>(Data.GetData()));
	});
}

// ============================================================================================ rendering maps
void ABlyskuchWeather::Rasterize()
{
	const float Tx = 2.f * MapHalf / R;
	TArray<float> Acc[8];
	for (TArray<float>& A : Acc)
	{
		A.SetNumZeroed(R * R);
	}
	// 0 cov, 1 top m, 2 anvil cov, 3 rain, 4 base m, 5 wall, 6 anvil base sum, 7 anvil top sum ; Scratch weight below
	TArray<float> AW, HailAcc, BigAcc, LowC, LowB, LowT, HiC, HiB, HiT, StR;
	for (TArray<float>* A : { &LowC, &LowB, &LowT, &HiC, &HiB, &HiT, &StR })
	{
		A->SetNumZeroed(R * R);
	}
	AW.SetNumZeroed(R * R);
	HailAcc.SetNumZeroed(R * R);
	BigAcc.SetNumZeroed(R * R);
	for (int32 y = 0; y < R; ++y)
		for (int32 x = 0; x < R; ++x)
		{
			const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
			const int32 i = y * R + x;
			Acc[0][i] = Sample(CuCov, P);
			Acc[1][i] = Sample(CuTop, P);
			Acc[4][i] = Sample(Lcl, P);
			// stratiform decks of the fronts: broken up by noise that drifts with the wind at their height
			const float Lc = Sample(StLowCov, P);
			const float Hc = Sample(StHiCov, P);
			const float Rn = Sample(StRain, P);
			if (Lc > 0.01f || Rn > 0.05f)
			{
				const FVector2D Q = P - StratDrift;
				const float Nz = FBlyskuchSynoptic::Fbm(float(Q.X) / 7000.f, float(Q.Y) / 7000.f, MotionTime / 5400.f, 3);
				LowC[i] = FMath::Clamp(Lc * FMath::Lerp(0.7f, 1.25f, Nz), 0.f, 1.f);
				LowB[i] = Sample(StLowBase, P) - 250.f * Nz;
				LowT[i] = Sample(StLowTop, P);
				const float Nr = FBlyskuchSynoptic::Fbm(float(Q.X) / 4500.f + 7.f, float(Q.Y) / 4500.f, MotionTime / 2400.f, 3);
				StR[i] = Rn * 1.9f * FMath::SmoothStep(0.3f, 0.8f, Nr);
			}
			if (Hc > 0.01f)
			{
				const FVector2D Q = P - StratDrift * 2.0;
				const float Nz = FBlyskuchSynoptic::Fbm(float(Q.X) / 16000.f + 3.f, float(Q.Y) / 9000.f, MotionTime / 9000.f, 3);
				HiC[i] = FMath::Clamp(Hc * FMath::Lerp(0.55f, 1.3f, Nz), 0.f, 1.f);
				HiB[i] = Sample(StHiBase, P);
				HiT[i] = Sample(StHiTop, P);
			}
		}
	auto Box = [&](const FVector2D& C, float Ext, int32& X0, int32& X1, int32& Y0, int32& Y1)
	{
		X0 = FMath::Max(0, FMath::FloorToInt((C.X - Ext + MapHalf) / Tx));
		X1 = FMath::Min(R - 1, FMath::CeilToInt((C.X + Ext + MapHalf) / Tx));
		Y0 = FMath::Max(0, FMath::FloorToInt((C.Y - Ext + MapHalf) / Tx));
		Y1 = FMath::Min(R - 1, FMath::CeilToInt((C.Y + Ext + MapHalf) / Tx));
	};
	auto Tower = [&](const FVector2D& Ctr, float Sig, float Base, float Top, float Mat)
	{
		int32 X0, X1, Y0, Y1;
		Box(Ctr, 3.f * Sig, X0, X1, Y0, Y1);
		for (int32 y = Y0; y <= Y1; ++y)
			for (int32 x = X0; x <= X1; ++x)
			{
				const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
				const float G = FMath::Exp(-FVector2D::DistSquared(P, Ctr) / (2.f * Sig * Sig));
				if (G < 0.02f) continue;
				const int32 i = y * R + x;
				const float Cov = FMath::Clamp(G * 1.6f, 0.f, 1.f) * Mat;
				Acc[0][i] = FMath::Max(Acc[0][i], Cov);
				Acc[1][i] = FMath::Max(Acc[1][i], Base + (Top - Base) * FMath::Sqrt(FMath::Clamp(G * 1.3f, 0.f, 1.f)));
				Acc[4][i] = FMath::Lerp(Acc[4][i], Base, FMath::Clamp(G * 2.5f, 0.f, 1.f));
			}
	};
	for (const FBlyskuchStormCell& C : Cells)
	{
		const float Mat = FMath::Clamp((C.Top - C.Base) / 3000.f, 0.2f, 1.f);
		const float Sig = C.Radius * 1.25f;
		Tower(C.Pos, Sig, C.Base, C.Top, Mat);
		if (C.bSupercell)
		{
			// flanking line of younger towers along the rear-flank gust front
			const FVector2D Dir = C.Vel.GetSafeNormal();
			const FVector2D Flank = (-Dir * 0.85f + RightPerp(Dir) * 0.5f).GetSafeNormal();
			const float Steps[4] = { 5500.f, 8500.f, 11500.f, 14500.f };
			const float Frac[4] = { 0.75f, 0.58f, 0.42f, 0.3f };
			for (int32 k = 0; k < 4; ++k)
			{
				Tower(C.Pos + Flank * Steps[k], Sig * 0.42f, C.Base + 80.f, C.Base + (C.Top - C.Base) * Frac[k] * (1.f - C.Decay), Mat * 0.9f);
			}
		}
		// rain core and wall cloud
		const FVector2D RC = C.RainCentre(Wind10 - C.Vel);
		const float SigR = C.bSupercell ? 2600.f : 1600.f + C.Radius * 0.2f;
		int32 X0, X1, Y0, Y1;
		Box(RC, 3.f * SigR, X0, X1, Y0, Y1);
		for (int32 y = Y0; y <= Y1; ++y)
			for (int32 x = X0; x <= X1; ++x)
			{
				const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
				const int32 i = y * R + x;
				Acc[3][i] = FMath::Max(Acc[3][i], C.Rain * FMath::Exp(-FVector2D::DistSquared(P, RC) / (2.f * SigR * SigR)));
			}
		// hail falls next to the updraft on the edge of the core; the largest drops (size sorting, melted hail, the first
		// drops of a young storm) on the updraft side
		{
			const FVector2D HC = C.Pos + (RC - C.Pos) * 0.45f;
			const float Young = C.Age < 1800.f ? FMath::Clamp(1.f - (C.Age - 600.f) / 1200.f, 0.f, 1.f) : 0.f;
			const float BigAmt = FMath::Max(FMath::Clamp((C.W - 10.f) / 20.f, 0.f, 1.f), Young) * (C.Rain > 1.f ? 1.f : 0.f);
			const float SigH = C.bSupercell ? 1600.f : 1100.f;
			Box(HC, 2500.f * 2.5f, X0, X1, Y0, Y1);
			for (int32 y = Y0; y <= Y1; ++y)
				for (int32 x = X0; x <= X1; ++x)
				{
					const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
					const int32 i = y * R + x;
					const float D2 = FVector2D::DistSquared(P, HC);
					BigAcc[i] = FMath::Max(BigAcc[i], BigAmt * FMath::Exp(-D2 / (2.f * 2500.f * 2500.f)));
					if (C.Hail > 0.5f)
					{
						const float G = FMath::Exp(-D2 / (2.f * SigH * SigH));
						if (G > 0.3f) HailAcc[i] = FMath::Max(HailAcc[i], C.Hail * FMath::Sqrt((G - 0.3f) / 0.7f));
					}
				}
		}
		if (C.Rotation > 0.05f)
		{
			Box(C.Pos, 3500.f, X0, X1, Y0, Y1);
			for (int32 y = Y0; y <= Y1; ++y)
				for (int32 x = X0; x <= X1; ++x)
				{
					const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
					const int32 i = y * R + x;
					Acc[5][i] = FMath::Max(Acc[5][i], C.Rotation * FMath::Exp(-FVector2D::DistSquared(P, C.Pos) / (2.f * 1100.f * 1100.f)));
				}
		}
	}
	for (const FBlyskuchAnvilPuff& A : Puffs)
	{
		const float Fade = A.Age > 0.5f * A.Life ? 1.f - (A.Age - 0.5f * A.Life) / (0.5f * A.Life) : 1.f;
		const float D = A.Density * Fade;
		const float Sig = A.Radius * 0.6f;
		int32 X0, X1, Y0, Y1;
		Box(A.Pos, 2.2f * Sig, X0, X1, Y0, Y1);
		for (int32 y = Y0; y <= Y1; ++y)
			for (int32 x = X0; x <= X1; ++x)
			{
				const FVector2D P(-MapHalf + (x + 0.5f) * Tx, -MapHalf + (y + 0.5f) * Tx);
				const int32 i = y * R + x;
				const float G = D * FMath::Exp(-FVector2D::DistSquared(P, A.Pos) / (2.f * Sig * Sig));
				Acc[2][i] = 1.f - (1.f - Acc[2][i]) * (1.f - G * 0.5f);
				AW[i] += G;
				Acc[6][i] += G * A.Base;
				Acc[7][i] += G * A.Top;
			}
	}
	for (int32 i = 0; i < R * R; ++i)
	{
		const float Mam = Acc[2][i];   // mammatus only under storm anvils
		// altostratus / cirrostratus share the upper slab with the anvils
		float Anv = Acc[2][i];
		if (HiC[i] > 0.f)
		{
			Anv = 1.f - (1.f - Anv) * (1.f - HiC[i]);
			AW[i] += HiC[i] * 2.f;
			Acc[6][i] += HiC[i] * 2.f * HiB[i];
			Acc[7][i] += HiC[i] * 2.f * HiT[i];
		}
		const float Ab = AW[i] > 1e-4f ? Acc[6][i] / AW[i] : 9000.f;
		const float At = AW[i] > 1e-4f ? Acc[7][i] / AW[i] : 12000.f;
		const float Rain = Acc[3][i] + StR[i];
		float Base = Acc[4][i];
		if (LowC[i] > 0.f)
		{
			Base = FMath::Lerp(Base, LowB[i], FMath::Clamp(LowC[i] * 1.5f, 0.f, 1.f) * (1.f - FMath::Clamp(Acc[3][i] / 20.f, 0.f, 1.f)));
		}
		// the cloud shader draws rain shafts from this: steady rain of the fronts falls as a thin even veil (small drops,
		// visibility of 10+ km), not as the dense curtains of a thunderstorm core
		MapA[i] = FFloat16Color(FLinearColor(Acc[0][i], Acc[1][i] / 1000.f, Anv, Acc[3][i] + 0.3f * StR[i]));
		MapB[i] = FFloat16Color(FLinearColor(Base / 1000.f, Acc[5][i], Ab / 1000.f, At / 1000.f));
		MapC[i] = FFloat16Color(FLinearColor(LowC[i], LowB[i] / 1000.f, LowT[i] / 1000.f, Mam));
		RainMap[i] = Rain;
		// what a satellite sees: opacity and the highest layer that is not thin
		const float Cu = FMath::Clamp(Acc[0][i] * 1.1f, 0.f, 1.f);
		SatCov[i] = 1.f - (1.f - Cu) * (1.f - 0.92f * Anv) * (1.f - LowC[i]);
		float Top = 0.f;
		if (LowC[i] > 0.25f) Top = FMath::Max(Top, LowT[i]);
		if (Cu > 0.15f) Top = FMath::Max(Top, Acc[1][i]);
		if (Anv > 0.2f) Top = FMath::Max(Top, At);
		SatTop[i] = Top;
	}
	HailMap = MoveTemp(HailAcc);
	BigMap = MoveTemp(BigAcc);
}

void ABlyskuchWeather::Upload()
{
	auto Send = [](UTexture2D* T, const TArray<FFloat16Color>& Src)
	{
		if (!T || !T->GetResource())
		{
			return;
		}
		const int32 Bytes = Src.Num() * sizeof(FFloat16Color);
		uint8* Data = static_cast<uint8*>(FMemory::Malloc(Bytes));
		FMemory::Memcpy(Data, Src.GetData(), Bytes);
		FUpdateTextureRegion2D* Region = new FUpdateTextureRegion2D(0, 0, 0, 0, R, R);
		T->UpdateTextureRegions(0, 1, Region, R * sizeof(FFloat16Color), sizeof(FFloat16Color), Data,
			[](uint8* D, const FUpdateTextureRegion2D* Rg) { FMemory::Free(D); delete Rg; });
	};
	Send(TexA, MapA);
	Send(TexB, MapB);
	Send(TexC, MapC);
	if (CloudMID)
	{
		CloudMID->SetVectorParameterValue(TEXT("Drift"), FLinearColor(Drift.X, Drift.Y, Drift.Z, 0.f));
	}
}

// ============================================================================================ lightning
float ABlyskuchWeather::GroundZ(const FVector2D& P) const
{
	FHitResult Hit;
	if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(P.X * 100.f, P.Y * 100.f, 900000.f), FVector(P.X * 100.f, P.Y * 100.f, -50000.f), ECC_WorldStatic))
	{
		return Hit.ImpactPoint.Z / 100.f;
	}
	return Sample(Elev, P);
}

void ABlyskuchWeather::SpawnBolt(const FBlyskuchStormCell& C, bool bCG)
{
	FBlyskuchBolt B;
	B.bCloudToGround = bCG;
	const FVector2D UpperRel = Wind10 - C.Vel;
	const FVector2D RC = C.RainCentre(UpperRel);
	float T = 0.f;
	const int32 Strokes = bCG ? Rng.RandRange(2, 5) : Rng.RandRange(2, 6);
	for (int32 k = 0; k < Strokes; ++k)
	{
		B.StrokeTimes.Add(T);
		T += Rng.FRandRange(0.035f, 0.11f);
	}
	if (bCG)
	{
		FVector2D G = RC + FVector2D(Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-1.f, 1.f)) * 2600.f;
		if (bForcedGround)
		{
			G = ForcedGround;
		}
		else if (Rng.FRand() < 0.08f)
		{
			G = C.Pos + UpperRel.GetSafeNormal() * Rng.FRandRange(8000.f, 15000.f) + FVector2D(Rng.FRandRange(-2000.f, 2000.f), Rng.FRandRange(-2000.f, 2000.f));
		}
		const float Gz = GroundZ(G);
		const FVector2D S2 = bForcedGround
			? G + (C.Pos - G).GetSafeNormal() * FMath::Min(FVector2D::Distance(C.Pos, G) * 0.2f, 900.f) + FVector2D(Rng.FRandRange(-500.f, 500.f), Rng.FRandRange(-500.f, 500.f))
			: G + (C.Pos - G) * 0.2f + FVector2D(Rng.FRandRange(-1500.f, 1500.f), Rng.FRandRange(-1500.f, 1500.f));
		const FVector S(S2.X * 100.f, S2.Y * 100.f, (C.Base + 500.f) * 100.f);
		const FVector E(G.X * 100.f, G.Y * 100.f, Gz * 100.f);
		// tortuous channel: midpoint displacement
		auto Fractal = [this](const FVector& A, const FVector& Bp, int32 Depth, float Rough)
		{
			TArray<FVector> Pts = { A, Bp };
			float Disp = FVector::Dist(A, Bp) * Rough;
			for (int32 L = 0; L < Depth; ++L)
			{
				TArray<FVector> Nx;
				Nx.Reserve(Pts.Num() * 2);
				for (int32 k = 0; k + 1 < Pts.Num(); ++k)
				{
					Nx.Add(Pts[k]);
					const FVector M = (Pts[k] + Pts[k + 1]) * 0.5f
						+ FVector(Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-0.35f, 0.35f)) * Disp;
					Nx.Add(M);
				}
				Nx.Add(Pts.Last());
				Pts = MoveTemp(Nx);
				Disp *= 0.55f;
			}
			return Pts;
		};
		const TArray<FVector> Main = Fractal(S, E, 7, 0.13f);
		for (int32 k = 0; k + 1 < Main.Num(); ++k)
		{
			B.A.Add(Main[k]);
			B.B.Add(Main[k + 1]);
			B.Width.Add(1.f);
		}
		const int32 NumBranches = Rng.RandRange(4, 9);
		for (int32 b = 0; b < NumBranches; ++b)
		{
			const int32 At = Rng.RandRange(4, int32(Main.Num() * 0.7f));
			const FVector From = Main[At];
			const float Rem = (From.Z - E.Z);
			const float Len = Rem * Rng.FRandRange(0.15f, 0.4f);
			const FVector Dir = FVector(Rng.FRandRange(-1.f, 1.f), Rng.FRandRange(-1.f, 1.f), -Rng.FRandRange(0.6f, 1.4f)).GetSafeNormal();
			const TArray<FVector> Br = Fractal(From, From + Dir * Len, 5, 0.18f);
			for (int32 k = 0; k + 1 < Br.Num(); ++k)
			{
				B.A.Add(Br[k]);
				B.B.Add(Br[k + 1]);
				B.Width.Add(FMath::Lerp(0.45f, 0.15f, float(k) / Br.Num()));
			}
		}
		B.Light = FVector(S.X, S.Y, FMath::Lerp(S.Z, E.Z, 0.35f));
		B.Peak = 1.f;
	}
	else
	{
		const FVector2D P = C.Pos + UpperRel.GetSafeNormal() * Rng.FRandRange(0.f, 6000.f)
			+ FVector2D(Rng.FRandRange(-3000.f, 3000.f), Rng.FRandRange(-3000.f, 3000.f));
		B.Light = FVector(P.X * 100.f, P.Y * 100.f, Rng.FRandRange(5500.f, FMath::Max(6000.f, C.Top - 2000.f)) * 100.f);
		B.Peak = Rng.FRandRange(0.4f, 0.8f);
	}

	// thunder: sound travels at 343 m/s
	if (APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0))
	{
		const float Dist = FVector::Dist(Cam->GetCameraLocation(), bCG && B.B.Num() ? (B.Light + B.B.Last()) * 0.5f : B.Light) / 100.f;
		const float Vol = FMath::Clamp(1.2f - Dist / 20000.f, 0.f, 1.f) * (bCG ? 1.f : 0.6f);
		const TArray<TObjectPtr<USoundBase>>& Pool = (Dist < 2500.f && ThunderNear.Num()) ? ThunderNear : ThunderFar;
		if (Vol > 0.02f && Pool.Num() > 0)
		{
			USoundBase* S = Pool[Rng.RandRange(0, Pool.Num() - 1)];
			const float Pitch = 1.f - FMath::Clamp(Dist / 40000.f, 0.f, 0.3f);
			FTimerHandle H;
			GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, S, Vol, Pitch]()
			{
				UGameplayStatics::PlaySound2D(this, S, Vol, Pitch);
			}), FMath::Max(0.05f, Dist / 343.f), false);
		}
		// channel width: about 1.5 px at any distance so it reads (plus bloom)
		for (int32 k = 0; k < B.A.Num(); ++k)
		{
			const FVector Mid = (B.A[k] + B.B[k]) * 0.5f;
			const FVector D = B.B[k] - B.A[k];
			const float Len = D.Size();
			const float Wd = FMath::Max(150.f, FVector::Dist(Cam->GetCameraLocation(), Mid) * 0.0011f) * FMath::Max(0.35f, B.Width[k]);
			B.Segs.Add(FTransform(FRotationMatrix::MakeFromZ(D / FMath::Max(Len, 1.f)).Rotator(), Mid, FVector(Wd / 100.f, Wd / 100.f, Len / 100.f)));
		}
	}
	const bool bCGBolt = B.bCloudToGround;
	Bolts.Add(MoveTemp(B));
	if (bCGBolt)
	{
		RebuildBoltMesh();
	}
}

void ABlyskuchWeather::RebuildBoltMesh()
{
	if (!BoltMesh)
	{
		return;
	}
	BoltMesh->ClearInstances();
	for (const FBlyskuchBolt& B : Bolts)
	{
		for (int32 k = 0; k < B.Segs.Num(); ++k)
		{
			const int32 Idx = BoltMesh->AddInstance(B.Segs[k], true);
			BoltMesh->SetCustomDataValue(Idx, 0, B.Width[k], false);
		}
	}
	BoltMesh->MarkRenderStateDirty();
}

void ABlyskuchWeather::UpdateLightning(float Dt)
{
	for (const FBlyskuchStormCell& C : Cells)
	{
		if (C.FlashRate <= 0.f)
		{
			continue;
		}
		// flashes follow game time; in fast-forward at most a few per real second so the sky does not strobe
		if (Rng.FRand() < FMath::Min(0.35f, C.FlashRate / 60.f * Dt * FMath::Max(TimeScale, 1.f)))
		{
			const float H = (C.Top - Sample(Elev, C.Pos)) / 1000.f;
			const float Z = FMath::Max(0.5f, 0.021f * H * H - 0.648f * H + 7.49f);   // IC : CG
			SpawnBolt(C, Rng.FRand() < 1.f / (1.f + Z));
		}
	}
	if (bBoltHold)
	{
		ForcedBoltTimer += Dt;
		if (ForcedBoltTimer > 2.2f && Bolts.Num() == 0)
		{
			ForcedBoltTimer = 0.f;
			FVector P;
			float Top;
			FVector2D V;
			if (GetFeatureStorm(P, Top, V))
			{
				ForceBolt(P);
			}
		}
	}
}

void ABlyskuchWeather::UpdateBolts(float Dt)
{
	float Glow = 0.f, CloudGlow = 0.f;
	FVector LightAt = FVector::ZeroVector;
	bool bGeometry = false;
	for (int32 b = Bolts.Num() - 1; b >= 0; --b)
	{
		FBlyskuchBolt& B = Bolts[b];
		B.Age += Dt;
		float G = 0.f;
		for (float S : B.StrokeTimes)
		{
			if (B.Age >= S) G += FMath::Exp(-(B.Age - S) / 0.035f);
		}
		G += 0.12f * FMath::Exp(-B.Age / 0.25f);
		const float Life = bBoltHold ? 1.6f : B.StrokeTimes.Last() + 0.5f;
		if (bBoltHold)
		{
			G = B.Age < Life ? 1.f : 0.f;
		}
		G = FMath::Min(G, 1.2f) * B.Peak;
		if (B.Age > Life)
		{
			if (B.bCloudToGround) bGeometry = true;
			Bolts.RemoveAt(b);
			continue;
		}
		if (G * (B.bCloudToGround ? 1.f : 0.7f) > CloudGlow)
		{
			CloudGlow = G * (B.bCloudToGround ? 1.f : 0.7f);
			LightAt = B.Light;
		}
		if (B.bCloudToGround) Glow = FMath::Max(Glow, G);
	}
	if (bGeometry)
	{
		RebuildBoltMesh();
	}
	if (BoltMID)
	{
		BoltMID->SetScalarParameterValue(TEXT("Glow"), Glow * SunLux * 18.f);
	}
	if (BoltMesh)
	{
		BoltMesh->SetVisibility(Glow > 0.01f);
	}
	if (CloudMID)
	{
		CloudMID->SetVectorParameterValue(TEXT("Flash"), FLinearColor(LightAt.X / 100.f, LightAt.Y / 100.f, LightAt.Z / 100.f, CloudGlow * SunLux * 1.2f));
	}
	if (FlashLight)
	{
		FlashLight->SetVisibility(CloudGlow > 0.01f);
		FlashLight->SetWorldLocation(LightAt);
		FlashLight->SetIntensity(CloudGlow * 4e6f * SunLux / 10.f);
	}
}

void ABlyskuchWeather::UpdateAudio(float Dt)
{
	if (!RainAudio)
	{
		return;
	}
	APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	const float Rain = Cam ? GetRainAt(Cam->GetCameraLocation()) : 0.f;
	const float Target = FMath::Clamp(Rain / 40.f, 0.f, 1.f);
	RainVolume += (Target - RainVolume) * FMath::Min(1.f, Dt / 2.f);
	if (RainVolume > 0.02f)
	{
		if (!RainAudio->IsPlaying()) RainAudio->Play();
		RainAudio->SetVolumeMultiplier(RainVolume);
	}
	else if (RainAudio->IsPlaying())
	{
		RainAudio->Stop();
	}
}

// ============================================================================================ tick & queries
void ABlyskuchWeather::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// game time: 1x by default; one step per 0.25 s at 1x, up to 10 game seconds per step in fast-forward
	StepAcc += FMath::Min(DeltaSeconds, 0.25f) * TimeScale;
	const float StepGame = FMath::Clamp(StepReal * TimeScale, StepReal, 10.f);
	int32 Budget = 40;
	while (StepAcc >= StepGame && Budget-- > 0)
	{
		StepAcc -= StepGame;
		Step(StepGame, true);
	}
	if (Budget <= 0)
	{
		StepAcc = 0.f;
	}
	RasterTimer += DeltaSeconds;
	if (RasterTimer >= 0.5f)
	{
		RasterTimer = 0.f;
		Rasterize();
		Upload();
	}
	UpdateSun();
	TickProducts(DeltaSeconds);
	TryApplyClouds();
	UpdateLightning(DeltaSeconds);
	UpdateBolts(DeltaSeconds);
	UpdateAudio(DeltaSeconds);
	UpdatePrecipitation(DeltaSeconds);
	UpdateOcean(DeltaSeconds);
	WetUploadTimer += DeltaSeconds;
	if (WetUploadTimer >= 1.f || !bWetUploaded)
	{
		WetUploadTimer = 0.f;
		bWetUploaded = true;
		UploadWetness();
	}

	LogTimer += DeltaSeconds;
	if (LogTimer > 30.f)
	{
		LogTimer = 0.f;
		FString S;
		for (const FBlyskuchStormCell& C : Cells)
		{
			S += FString::Printf(TEXT(" [#%d %s %.0f,%.0f km w%.0f top%.1f rain%.0f fl%.1f decay%.2f]"), C.Id, C.bSupercell ? TEXT("SC") : TEXT("cell"),
				C.Pos.X / 1000.f, C.Pos.Y / 1000.f, C.W, C.Top / 1000.f, C.Rain, C.FlashRate, C.Decay);
		}
		float MaxCape = 0.f, MinCin = 1e6f;
		for (int32 i = 0; i < N * N; ++i)
		{
			if (Land[i] > 0.5f) { MaxCape = FMath::Max(MaxCape, Cape[i]); MinCin = FMath::Min(MinCin, Cin[i]); }
		}
		const FBlyskuchConditions Cn = GetConditions(FVector::ZeroVector);
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather %s %s x%.0f heating %.2f cape %.0f cin %.0f | %s, %s | storms %d puffs %d:%s"),
			*GetDateText(), *GetClockText(), TimeScale, Heating, MaxCape, MinCin, *Cn.Sky, *Cn.Synopsis, Cells.Num(), Puffs.Num(), *S);
	}
}

float ABlyskuchWeather::SampleMap(const TArray<float>& M, const FVector& Location) const
{
	if (M.Num() != R * R)
	{
		return 0.f;
	}
	const float Tx = 2.f * MapHalf / R;
	const float fx = FMath::Clamp((Location.X / 100.f + MapHalf) / Tx - 0.5f, 0.f, R - 1.001f);
	const float fy = FMath::Clamp((Location.Y / 100.f + MapHalf) / Tx - 0.5f, 0.f, R - 1.001f);
	const int32 x = int32(fx), y = int32(fy);
	const float u = fx - x, v = fy - y;
	const int32 i = y * R + x;
	return FMath::Lerp(FMath::Lerp(M[i], M[i + 1], u), FMath::Lerp(M[i + R], M[i + R + 1], u), v);
}

float ABlyskuchWeather::GetHailAt(const FVector& Location) const
{
	return SampleMap(HailMap, Location);
}

void ABlyskuchWeather::UpdateOcean(float Dt)
{
	if (!OceanMPC)
	{
		OceanMPC = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/Materials/MPC_Ocean.MPC_Ocean"));
		if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Water/SM_OceanNear.SM_OceanNear")))
		{
			OceanNear = NewObject<UStaticMeshComponent>(this, TEXT("OceanNear"));
			OceanNear->SetStaticMesh(M);
			OceanNear->SetMobility(EComponentMobility::Movable);
			OceanNear->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			OceanNear->SetCastShadow(false);
			OceanNear->bAffectDistanceFieldLighting = false;
			OceanNear->SetAbsolute(true, true, true);
			OceanNear->SetupAttachment(RootComponent);
			OceanNear->RegisterComponent();
		}
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: ocean MPC %d near grid %d"), OceanMPC != nullptr, OceanNear != nullptr);
		if (!OceanMPC)
		{
			OceanMPC = NewObject<UMaterialParameterCollection>(this);   // keep trying only once
		}
	}
	APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Cam)
	{
		return;
	}
	const FVector L = Cam->GetCameraLocation();
	if (OceanNear)
	{
		// snap to 2 m so the grid does not crawl over the waves while hovering
		OceanNear->SetWorldLocation(FVector(FMath::GridSnap(L.X, 200.0), FMath::GridSnap(L.Y, 200.0), 0.0));
	}
	// sea state: wave height grows with the wind (and the gust front of a storm), but only over minutes
	const FVector W = GetWindAt(FVector(L.X, L.Y, 1000.0)) / 100.f;
	const float U = FVector2D(W.X, W.Y).Size();
	// a background swell from far-away weather even when it is calm here, wind sea on top
	const float Target = FMath::Clamp(0.75f + 0.011f * U * U, 0.75f, 4.5f);
	WaveAmp = WaveAmp < 0.f ? Target : WaveAmp + (Target - WaveAmp) * FMath::Min(1.f, Dt * FMath::Max(1.f, TimeScale) / 240.f);
	if (U > 1.f)
	{
		WaveDir = FMath::Lerp(WaveDir, FVector2D(W.X, W.Y) / U, FMath::Min(1.f, Dt * FMath::Max(1.f, TimeScale) / 600.f));
	}
	if (OceanMPC && OceanMPC->GetScalarParameterByName(TEXT("WaveAmp")))
	{
		UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("WaveAmp"), WaveAmp);
		UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("WindX"), float(WaveDir.X));
		UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("WindY"), float(WaveDir.Y));
	}
	// the wind the grass and the trees feel right now (near the ground, follows gusts within seconds)
	if (OceanMPC && OceanMPC->GetScalarParameterByName(TEXT("WindSpeed")))
	{
		const FVector Wg = GetWindAt(FVector(L.X, L.Y, (Sample(Elev, FVector2D(L.X, L.Y) / 100.0) + 3.0) * 100.0)) / 100.f;
		const FVector2D Wh(Wg.X, Wg.Y);
		const float A = FMath::Min(1.f, Dt / 2.5f);
		GrassWind = GrassWind + (Wh - GrassWind) * A;
		const float Us = GrassWind.Size();
		UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("WindSpeed"), Us);
		if (Us > 0.3f)
		{
			UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("GustX"), float(GrassWind.X / Us));
			UKismetMaterialLibrary::SetScalarParameterValue(this, OceanMPC, TEXT("GustY"), float(GrassWind.Y / Us));
		}
	}
}

void ABlyskuchWeather::UpdatePrecipitation(float Dt)
{
	APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0);
	if (!Cam)
	{
		return;
	}
	const FVector L = Cam->GetCameraLocation();
	const FVector2D P(L.X / 100.f, L.Y / 100.f);
	const float Rain = SampleMap(RainMap, L);
	const float Hail = SampleMap(HailMap, L);
	const float Big = SampleMap(BigMap, L);
	const bool bBelowBase = L.Z / 100.f < Sample(Lcl, P) + 200.f;
	// wind drives the drops: low-level flow plus the storm outflow, with gusts
	const FVector W = GetWindAt(L) / 100.f;
	const float Gust = 1.f + 0.25f * FMath::Sin(MotionTime * 0.9f) * FMath::Sin(MotionTime * 0.37f + 1.3f);
	const FLinearColor Wind(W.X * Gust, W.Y * Gust, 0.f, 0.f);

	// Marshall-Palmer drop sizes; fewer but bigger drops in the large-drop zone
	const float Density = FMath::Clamp(FMath::Pow(FMath::Max(Rain, 0.f) / 100.f, 0.6f), 0.f, 1.f) * (1.f - 0.45f * Big);
	const float Lambda = 4.1f * FMath::Pow(FMath::Max(Rain, 0.5f), -0.21f) * (1.f - 0.6f * Big);
	const bool bRain = bBelowBase && Rain > 0.3f;
	for (int32 k = 0; k < RainLayers.Num(); ++k)
	{
		RainLayers[k]->SetVisibility(bRain);
		if (bRain)
		{
			RainLayers[k]->SetWorldLocation(L);
			RainMIDs[k]->SetScalarParameterValue(TEXT("Density"), Density);
			RainMIDs[k]->SetScalarParameterValue(TEXT("Lambda"), Lambda);
			RainMIDs[k]->SetVectorParameterValue(TEXT("Wind"), Wind);
		}
	}
	const bool bHail = bBelowBase && Hail > 0.3f;
	if (HailLayer && HailMID)
	{
		HailLayer->SetVisibility(bHail);
		if (bHail)
		{
			HailLayer->SetWorldLocation(L);
			HailMID->SetScalarParameterValue(TEXT("Density"), FMath::Clamp(0.08f + Hail / 6.f, 0.f, 1.f));
			HailMID->SetScalarParameterValue(TEXT("MaxD"), Hail);
			HailMID->SetVectorParameterValue(TEXT("Wind"), Wind);
		}
	}
	// splashes on the ground under the camera
	GroundTimer -= Dt;
	if (GroundTimer <= 0.f)
	{
		GroundTimer = 0.2f;
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(BlyskuchRainGround), false);
		CamGroundZ = GetWorld()->LineTraceSingleByChannel(Hit, L, L - FVector(0, 0, 6000.f), ECC_Visibility, Q) ? Hit.ImpactPoint.Z : -1e7f;
	}
	const bool bSplash = bRain && L.Z - CamGroundZ < 4000.f;
	if (SplashLayer && SplashMID)
	{
		SplashLayer->SetVisibility(bSplash);
		if (bSplash)
		{
			SplashLayer->SetWorldLocation(FVector(L.X, L.Y, CamGroundZ));
			SplashMID->SetScalarParameterValue(TEXT("Density"), FMath::Clamp(FMath::Pow(Rain / 60.f, 0.7f) + Hail * 0.2f, 0.f, 1.f));
			SplashMID->SetScalarParameterValue(TEXT("Ground"), CamGroundZ);
			SplashMID->SetScalarParameterValue(TEXT("Big"), FMath::Max(Big, FMath::Clamp(Hail, 0.f, 1.f)));
		}
	}
	// rain scatters light: visibility falls to ~1-2 km in a downpour (extinction ~0.25 R^0.63 per km)
	if (Fog.IsValid() && FogBase >= 0.f)
	{
		const float Target = FogBase * (1.f + (bBelowBase ? 0.2f * FMath::Pow(FMath::Max(Rain, 0.f), 0.63f) : 0.f));
		FogNow = FogNow < 0.f ? FogBase : FogNow + (Target - FogNow) * FMath::Min(1.f, Dt / 3.f);
		Fog->SetFogDensity(FogNow);
		// under the storm the haze is lit by a grey overcast, not by the blue sky and the sun
		const float Overcast = L.Z / 100.f < Sample(StLowBase, P) ? 0.75f * Sample(StLowCov, P) : 0.f;   // under a frontal deck
		const float RT = FMath::Max(bBelowBase ? FMath::Clamp(Rain / 15.f, 0.f, 1.f) : 0.f, Overcast);
		FogDark += (RT - FogDark) * FMath::Min(1.f, Dt / 3.f);
		const float Lum = FogInscBase.GetLuminance();
		Fog->SetFogInscatteringColor(FMath::Lerp(FogInscBase, FLinearColor(Lum, Lum, Lum) * 0.35f, FogDark));
		Fog->SetSkyAtmosphereAmbientContributionColorScale(FMath::Lerp(FogSkyBase, FLinearColor(0.12f, 0.12f, 0.13f), FogDark));
		Fog->SetDirectionalInscatteringColor(FogDirBase * (1.f - FogDark));
		if (SkyLightC.IsValid() && SkyBase >= 0.f)
		{
			// the sky capture still sees blue sky around the storm: under the cloud the light is dim and grey, so
			// rain curtains, wet streets and puddles must not glow blue
			SkyLightC->SetIntensity(SkyBase * (1.f - 0.3f * FogDark));
			SkyLightC->SetLightColor(FMath::Lerp(SkyColorBase, FLinearColor(1.f, 0.9f, 0.76f), FogDark));
		}
		if (Atmo.IsValid() && AtmoAPBase >= 0.f)
		{
			// the clear-air Rayleigh blue must not tint the rain haze and the distant city: under the storm the
			// atmosphere's sky and aerial perspective turn a dim, neutral grey and the (grey) height fog takes over
			Atmo->SetSkyAndAerialPerspectiveLuminanceFactor(FMath::Lerp(AtmoLumBase, AtmoLumBase * FLinearColor(0.72f, 0.64f, 0.52f), FogDark));
			Atmo->SetAerialPespectiveViewDistanceScale(FMath::Lerp(AtmoAPBase, AtmoAPBase * 0.3f, FogDark));
		}
		if (StormGrade)
		{
			// light under a storm is diffuse and grey: the blue of the open sky is gone
			StormGrade->BlendWeight = FogDark;
			StormGrade->SetVisibility(FogDark > 0.01f);
		}
	}
	if (HailAudio)
	{
		const float T = FMath::Clamp(Hail / 2.f, 0.f, 1.f);
		HailVolume += (T - HailVolume) * FMath::Min(1.f, Dt);
		if (HailVolume > 0.02f)
		{
			if (!HailAudio->IsPlaying()) HailAudio->Play();
			HailAudio->SetVolumeMultiplier(HailVolume);
		}
		else if (HailAudio->IsPlaying())
		{
			HailAudio->Stop();
		}
	}
	PrecipLogTimer += Dt;
	if (PrecipLogTimer > 10.f)
	{
		PrecipLogTimer = 0.f;
		UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: at camera rain %.1f mm/h hail %.1f cm big %.2f wind %.1f,%.1f m/s fog %.4f agl %.0f m"),
			Rain, Hail, Big, W.X, W.Y, FogNow, (L.Z - CamGroundZ) / 100.f);
	}
}

float ABlyskuchWeather::GetRainAt(const FVector& Location) const
{
	if (RainMap.Num() != R * R)
	{
		return 0.f;
	}
	const float Tx = 2.f * MapHalf / R;
	const int32 x = FMath::Clamp(FMath::FloorToInt((Location.X / 100.f + MapHalf) / Tx), 0, R - 1);
	const int32 y = FMath::Clamp(FMath::FloorToInt((Location.Y / 100.f + MapHalf) / Tx), 0, R - 1);
	return RainMap[y * R + x];
}

FVector ABlyskuchWeather::GetWindAt(const FVector& Location) const
{
	if (ColdPool.Num() != N * N)
	{
		return FVector(Wind0.X, Wind0.Y, 0.f) * 100.f;
	}
	const FVector2D P(Location.X / 100.f, Location.Y / 100.f);
	const float E = 250.f;
	const float Gx = (Sample(ColdPool, P + FVector2D(E, 0)) - Sample(ColdPool, P - FVector2D(E, 0))) / (2.f * E);
	const float Gy = (Sample(ColdPool, P + FVector2D(0, E)) - Sample(ColdPool, P - FVector2D(0, E))) / (2.f * E);
	const FVector2D W = Wind0 - FVector2D(Gx, Gy) * 2500.f;   // outflow blows from the cold pool outwards
	return FVector(W.X, W.Y, 0.f) * 100.f;
}

bool ABlyskuchWeather::GetFeatureStorm(FVector& OutUpdraft, float& OutTop, FVector2D& OutMotion) const
{
	const FBlyskuchStormCell* Best = nullptr;
	float BestScore = 0.f;
	for (const FBlyskuchStormCell& C : Cells)
	{
		const bool bInside = FMath::Abs(C.Pos.X) < 26000.f && FMath::Abs(C.Pos.Y) < 28000.f;
		const float Score = (C.Top / 1000.f) * C.W * (C.bSupercell ? 1.5f : 1.f) * (1.f - 0.7f * C.Decay) * (bInside ? 1.f : 0.3f);
		if (Score > BestScore)
		{
			BestScore = Score;
			Best = &C;
		}
	}
	if (!Best)
	{
		return false;
	}
	OutUpdraft = FVector(Best->Pos.X, Best->Pos.Y, Best->Base) * 100.f;
	OutTop = Best->Top * 100.f;
	OutMotion = Best->Vel;
	return true;
}

void ABlyskuchWeather::SpawnStorm(const FVector& Location, bool bSupercell)
{
	const FVector2D P(Location.X / 100.f, Location.Y / 100.f);
	FBlyskuchStormCell C;
	C.Id = NextId++;
	C.Pos = P;
	C.bSupercell = bSupercell;
	C.Vel = bSupercell ? RightMover : MeanWind;
	C.Age = 1500.f;
	C.Base = Sample(Lcl, P);
	C.W = 0.45f * FMath::Sqrt(2.f * FMath::Max(1500.f, Sample(Cape, P)));
	C.Top = FMath::Max(Sample(El, P), 11000.f) + C.W * 30.f;
	C.Radius = bSupercell ? 3500.f : 2200.f;
	C.Rain = 2.f * C.W;
	C.Rotation = bSupercell ? 0.7f : 0.f;
	Cells.Add(C);
	// an anvil already streaming downwind
	for (int32 k = 0; k < 14; ++k)
	{
		FBlyskuchAnvilPuff A;
		A.Age = k * 240.f;
		A.Pos = P + Wind10 * 0.85f * A.Age;
		A.Radius = C.Radius * 1.5f + 2.2f * 2400.f * (1.f - FMath::Exp(-A.Age / 2400.f));
		A.Density = 0.9f;
		A.Top = C.Top - 300.f;
		A.Base = A.Top - 3000.f;
		A.Life = 5400.f;
		Puffs.Add(A);
	}
	Rasterize();
	Upload();
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: spawned %s at %.1f, %.1f km, top %.1f km"), bSupercell ? TEXT("supercell") : TEXT("storm"), P.X / 1000.f, P.Y / 1000.f, C.Top / 1000.f);
}

void ABlyskuchWeather::DebugCoreAt(const FVector& Location, int32 Kind, float SoakSeconds)
{
	// pick the strongest storm (or start a supercell) and move it so the wanted part of it is over Location
	int32 Best = INDEX_NONE;
	float BestScore = 0.f;
	for (int32 c = 0; c < Cells.Num(); ++c)
	{
		const FBlyskuchStormCell& C = Cells[c];
		const float Score = C.W * C.Rain * (1.f - C.Decay);
		if (Score > BestScore)
		{
			BestScore = Score;
			Best = c;
		}
	}
	if (Best == INDEX_NONE || Cells[Best].Rain < 40.f || (Kind == 1 && Cells[Best].Hail < 1.5f))
	{
		SpawnStorm(Location, true);
		Best = Cells.Num() - 1;
	}
	FBlyskuchStormCell& C = Cells[Best];
	C.Decay = 0.f;
	C.Hail = C.W > 18.f ? (C.W - 14.f) * 0.22f : 0.f;
	const FVector2D Target(Location.X / 100.f, Location.Y / 100.f);
	const FVector2D RC = C.RainCentre(Wind10 - C.Vel);
	FVector2D Off = RC - C.Pos;   // 0: heart of the rain core
	if (Kind == 1 || Kind == 2)
	{
		Off = (RC - C.Pos) * 0.45f;   // hail / large drops next to the updraft
	}
	else if (Kind == 3)
	{
		Off = RC - C.Pos + (RC - C.Pos).GetSafeNormal() * 5500.f;   // light rain on the far edge of the core
	}
	C.Pos = Target - Off;
	for (int32 c = Cells.Num() - 1; c >= 0; --c)
	{
		if (c != Best && FVector2D::Distance(Cells[c].Pos, C.Pos) < 14000.f)
		{
			Cells[c].Decay = 1.f;
			Cells[c].Rain = 0.f;
			Cells[c].W = 0.f;
		}
	}
	Rasterize();
	Upload();
	for (int32 k = 0; k < 30; ++k)
	{
		UpdateWetness(SoakSeconds / 30.f);
	}
	if (Kind == 4)
	{
		// after the storm: it has moved on, the streets stay wet
		C.Pos += C.Vel.GetSafeNormal() * 30000.f;
		Rasterize();
		Upload();
		for (int32 k = 0; k < 10; ++k)
		{
			UpdateWetness(60.f);
		}
	}
	UploadWetness();
	UE_LOG(LogBlyskuchWeather, Display, TEXT("weather: core %d over %.1f,%.1f km: rain %.0f mm/h hail %.1f cm big %.2f"), Kind,
		Target.X / 1000.f, Target.Y / 1000.f, SampleMap(RainMap, Location), SampleMap(HailMap, Location), SampleMap(BigMap, Location));
}

void ABlyskuchWeather::ForceBolt(const FVector& Near)
{
	const FBlyskuchStormCell* Best = nullptr;
	float BestD = FLT_MAX;
	const FVector2D P(Near.X / 100.f, Near.Y / 100.f);
	for (const FBlyskuchStormCell& C : Cells)
	{
		const float D = FVector2D::Distance(C.Pos, P);
		if (D < BestD)
		{
			BestD = D;
			Best = &C;
		}
	}
	if (Best)
	{
		SpawnBolt(*Best, true);
	}
}

void ABlyskuchWeather::ForceBoltAt(const FVector& Ground)
{
	bForcedGround = true;
	ForcedGround = FVector2D(Ground.X / 100.0, Ground.Y / 100.0);
	ForceBolt(Ground);
	bForcedGround = false;
}

// ============================================================================================ conditions
FBlyskuchConditions ABlyskuchWeather::GetConditions(const FVector& Location) const
{
	FBlyskuchConditions C;
	if (Ts.Num() != N * N || AirCol.Num() != N * N)
	{
		return C;
	}
	const FVector2D P(Location.X / 100.0, Location.Y / 100.0);
	const FVector2D Km = ToKm(Location);
	const bool bInside = FMath::Abs(P.X) < MapHalf && FMath::Abs(P.Y) < MapHalf;
	C.T = Sample(Ts, P) - Sample(ColdPool, P);
	C.Td = FMath::Min(Sample(Td, P) - 0.3f * Sample(ColdPool, P), C.T);
	C.Pressure = Syn.Pressure(Km) + 0.6f * Sample(ColdPool, P);   // sea-level pressure; the cold pool is a meso-high
	const FVector W = GetWindAt(Location);
	C.Wind = FVector2D(W.X, W.Y) / 100.0;
	C.Rain = bInside ? GetRainAt(Location) : 0.f;
	C.Hail = bInside ? GetHailAt(Location) : 0.f;
	C.Cloud = SampleMap(SatCov, Location);
	for (const FBlyskuchStormCell& S : Cells)
	{
		if (S.FlashRate > 0.2f && FVector2D::Distance(S.Pos, P) < 22000.f)
		{
			C.bThunder = true;
		}
	}
	if (C.Hail > 0.5f) C.Sky = TEXT("Hail");
	else if (C.bThunder && C.Rain > 2.f) C.Sky = TEXT("Thunderstorm");
	else if (C.Rain > 15.f) C.Sky = TEXT("Downpour");
	else if (C.Rain > 2.f) C.Sky = TEXT("Rain");
	else if (C.Rain > 0.3f) C.Sky = TEXT("Light rain");
	else if (C.bThunder) C.Sky = TEXT("Thunder nearby");
	else if (C.Cloud > 0.9f) C.Sky = TEXT("Overcast");
	else if (C.Cloud > 0.6f) C.Sky = TEXT("Cloudy");
	else if (C.Cloud > 0.25f) C.Sky = TEXT("Partly cloudy");
	else C.Sky = SolarElevation(GetGameHours()) > 0.f ? TEXT("Clear") : TEXT("Clear night");

	const FBlyskuchAir A = Syn.Air(Km);
	switch (A.Sector)
	{
	case EBlyskuchSector::High: C.Synopsis = TEXT("High pressure"); break;
	case EBlyskuchSector::WarmSector: C.Synopsis = TEXT("Warm sector of a low"); break;
	case EBlyskuchSector::ColdAir: C.Synopsis = TEXT("Cold air behind the front"); break;
	case EBlyskuchSector::CoolAir: C.Synopsis = TEXT("Ahead of a warm front"); break;
	case EBlyskuchSector::Core: C.Synopsis = TEXT("Centre of a low"); break;
	case EBlyskuchSector::Tropical: C.Synopsis = TEXT("Tropical disturbance"); break;
	default: C.Synopsis = TEXT("Trade winds, subtropical high"); break;
	}
	int32 Type;
	float Dist, Hours;
	if (Syn.NextFront(Km, Type, Dist, Hours))
	{
		C.Synopsis += FString::Printf(TEXT(" · %s front in ~%s (%.0f km)"), Type == 0 ? TEXT("cold") : TEXT("warm"),
			Hours < 1.f ? *FString::Printf(TEXT("%.0f min"), FMath::Max(5.f, Hours * 60.f)) : *FString::Printf(TEXT("%.0f h"), Hours), Dist);
	}
	return C;
}

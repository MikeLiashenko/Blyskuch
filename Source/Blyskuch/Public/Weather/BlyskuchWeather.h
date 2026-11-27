#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Weather/BlyskuchSynoptic.h"
#include "BlyskuchWeather.generated.h"

class UTexture2D;
class UMaterialInstanceDynamic;
class UVolumetricCloudComponent;
class UInstancedStaticMeshComponent;
class UPointLightComponent;
class UAudioComponent;
class USoundBase;
class ADirectionalLight;
class UStaticMeshComponent;
class UTextureRenderTarget2D;
class UExponentialHeightFogComponent;

/** One convective storm, followed as a Lagrangian object: its updraft, precipitation core and electrical activity. */
struct FBlyskuchStormCell
{
	int32 Id = 0;
	FVector2D Pos = FVector2D::ZeroVector;   // updraft centre, m
	FVector2D Vel = FVector2D::ZeroVector;   // motion, m/s
	float Age = 0.f;        // evolution time, s
	float W = 2.f;          // peak updraft, m/s
	float Top = 0.f;        // cloud top, m above sea level
	float Base = 1200.f;    // cloud base, m
	float Radius = 1200.f;  // updraft radius, m
	float Rain = 0.f;       // core rain rate, mm/h
	float Rotation = 0.f;   // mesocyclone strength 0..1
	float Hail = 0.f;       // largest hail, cm
	float FlashRate = 0.f;  // flashes per minute
	float Decay = 0.f;      // 0 = vigorous .. 1 = collapsed
	float AnvilTimer = 0.f;
	bool bSupercell = false;

	/** forward-flank precipitation core: downshear of the updraft (storm-relative upper wind) */
	FVector2D RainCentre(const FVector2D& UpperRel) const;
};

/** A parcel of anvil cirrus blown off a storm top; it drifts with the upper wind, spreads and thins out. */
struct FBlyskuchAnvilPuff
{
	FVector2D Pos = FVector2D::ZeroVector;
	float Radius = 2000.f;
	float Density = 1.f;
	float Base = 9000.f;
	float Top = 12000.f;
	float Age = 0.f;
	float Life = 5400.f;
};

/** A lightning discharge in flight. */
struct FBlyskuchBolt
{
	TArray<FVector> A, B;        // segment ends, cm
	TArray<float> Width;         // relative width / brightness
	TArray<FTransform> Segs;     // instance transforms (cylinder per segment)
	TArray<float> StrokeTimes;   // return strokes, s after start
	FVector Light = FVector::ZeroVector; // where the flash lights the cloud, cm
	float Age = 0.f;
	float Peak = 1.f;
	bool bCloudToGround = true;
};

/** Weather products for the HUD (radar / satellite / surface analysis). */
enum class EBlyskuchProduct : uint8
{
	Radar,
	SatVis,
	SatIR,
	Synoptic,
	Count
};

/** What the weather is like at a point (HUD readout). */
struct FBlyskuchConditions
{
	float T = 0.f, Td = 0.f, Pressure = 1013.f;   // C, C, hPa (station level)
	FVector2D Wind = FVector2D::ZeroVector;      // m/s
	float Rain = 0.f, Hail = 0.f, Cloud = 0.f;    // mm/h, cm, 0..1
	bool bThunder = false;
	FString Sky;        // short condition
	FString Synopsis;   // which air / fronts
};

/** A stored radar / satellite frame for the loops. */
struct FBlyskuchProductFrame
{
	double Hours = 0.0;
	TArray<uint8> Data;
};

/**
 * Thunderstorm weather over the 64 km world.
 *
 * Physics (all on a 128 x 128 grid of 500 m columns, see Tools/weather/gen_weather.py):
 *  - every column has a surface temperature / dew point (sun heating, height, foehn drying in the lee of the ridge)
 *    under a fixed free atmosphere (7 K/km to a 12.5 km tropopause) with a capping inversion; a surface parcel is lifted
 *    (dry adiabat to the LCL, then a moist adiabat) giving LCL, CIN, CAPE and the equilibrium level.
 *  - lift from upslope flow, the afternoon sea-breeze front and gust fronts (cold-pool edges) breaks the cap and
 *    starts storm cells where CAPE is large.
 *  - a cell's updraft follows 0.45 sqrt(2 CAPE), its top climbs to the equilibrium level plus an overshoot,
 *    rain starts after ~10 min, rain-cooled outflow builds a cold pool that spreads and lifts the air at its edge
 *    (new cells), and undercuts weak-shear storms. With deep shear >= 18 m/s strong cells become supercells that
 *    move right of the mean wind (Bunkers) and keep a rotating updraft (wall cloud).
 *  - flash rate from cloud-top height (Price & Rind 1992), IC/CG split from Price & Rind 1993; thunder is delayed by
 *    distance / 343 m/s.
 * Rendering: two 256^2 float maps feed M_StormClouds on the VolumetricCloud (towers, anvils, mammatus, rain shafts),
 * bolts are instanced segments of M_Lightning with a point light, the sky light captures the clouds in real time.
 *
 * Synoptic weather (FBlyskuchSynoptic): cyclones with warm and cold fronts, highs and tropical waves pass over the island from
 * different directions; every column takes its air mass (free-atmosphere temperature, dew point, cap), forced lift and
 * stratiform cloud / rain from them, so thunderstorms only form on the days the air allows (warm sector, cold-front lines,
 * the odd isolated storm under the trade winds) and the cloud shield of a warm front brings hours of steady rain.
 * Game clock: days from 1 June at 27 N, the sun (and a moon at night) follow it; time runs at 1x by default, faster on demand.
 *
 * Command line: -BlyskuchWeatherWarp=<minutes> pre-simulates, -BlyskuchBoltHold keeps bolts lit for screenshots,
 * -BlyskuchWeatherSeed=<n>, -BlyskuchDay=<1..> -BlyskuchHour=<0..24> start time, -BlyskuchTimeScale=<x>,
 * -BlyskuchScenario=<warmsector|coldfront|postfrontal|warmfront|cirrus|occluded|high|fair|tropical>.
 */
UCLASS()
class BLYSKUCH_API ABlyskuchWeather : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchWeather();

	virtual void Tick(float DeltaSeconds) override;

	/** rain rate at a point, mm/h */
	float GetRainAt(const FVector& Location) const;
	/** largest hailstones falling at a point, cm (0 = none) */
	float GetHailAt(const FVector& Location) const;
	/** low-level wind (synoptic flow plus storm outflow), cm/s */
	FVector GetWindAt(const FVector& Location) const;
	/** most photogenic storm: location of its updraft (cm, z = cloud base) and its top (cm); false if there is none */
	bool GetFeatureStorm(FVector& OutUpdraft, float& OutTop, FVector2D& OutMotion) const;
	const TArray<FBlyskuchStormCell>& GetCells() const { return Cells; }

	/** start a storm (debug / scripted): a strong cell near the given point */
	void SpawnStorm(const FVector& Location, bool bSupercell);
	/** debug / screenshots: move the strongest storm so its rain core (0), hail (1), large-drop zone (2) or light-rain edge (3)
	 * is over Location, and let the ground soak for SoakSeconds */
	void DebugCoreAt(const FVector& Location, int32 Kind, float SoakSeconds);
	/** fire a lightning bolt from the nearest storm */
	void ForceBolt(const FVector& Near);
	/** cloud-to-ground bolt from the nearest storm that hits Ground (cinematics) */
	void ForceBoltAt(const FVector& Ground);

	// ------------------------------------------------------------------ clock
	double GetGameHours() const { return StartHours + SimTime / 3600.0; }
	int32 GetDay() const { return FMath::FloorToInt(GetGameHours() / 24.0) + 1; }
	float GetHourOfDay() const { return float(FMath::Fmod(GetGameHours(), 24.0)); }
	FString GetClockText() const;
	FString GetDateText() const;
	float GetTimeScale() const { return TimeScale; }
	void StepTimeScale(int32 Dir);
	void SetTimeScale(float Scale);
	/** sun elevation (deg) at game time H, X km east of the island (local solar time) */
	static float SolarElevation(double H, float XKm = 0.f);

	// ------------------------------------------------------------------ synoptic weather
	const FBlyskuchSynoptic& GetSynoptic() const { return Syn; }
	FBlyskuchConditions GetConditions(const FVector& Location) const;
	/** km from the island centre */
	static FVector2D ToKm(const FVector& L) { return FVector2D(L.X / 100000.0, L.Y / 100000.0); }

	// ------------------------------------------------------------------ products (radar, satellite, surface analysis)
	static float ProductWindowKm(int32 Scale);
	void SetProductView(EBlyskuchProduct Product, int32 Scale, bool bOpen);
	void ToggleProductLoop() { bProductLoop = !bProductLoop; ProductLoopTimer = 0.f; bViewDirty = true; }
	bool IsProductLoop() const { return bProductLoop && ProductHasLoop(); }
	bool ProductHasLoop() const;
	FVector2D GetRadarSite() const { return RadarSite; }
	UTexture2D* GetProductTexture() const { return ViewProduct == EBlyskuchProduct::Radar ? RadarTex.Get() : ProductTex.Get(); }
	UTexture2D* GetGeoTexture(int32 Scale) const { return GeoTex.IsValidIndex(Scale) ? GeoTex[Scale].Get() : nullptr; }
	/** game time of the frame on screen */
	double GetProductFrameHours() const { return ProductShownHours; }
	bool IsProductReady() const { return ProductShownHours > -1e8; }

protected:
	virtual void BeginPlay() override;

private:
	// ------------------------------------------------------------------ static fields
	bool LoadBase();
	void BuildStaticFields();

	// ------------------------------------------------------------------ simulation
	void Step(float Dt, bool bRender);
	void UpdateSynoptic();
	void UpdateSun();
	void ComputeBarrier(const FVector2D& UpwindDir);
	void UpdateEnvironment(float DtEvolve);
	void ComputeColumn(int32 i);
	void UpdateColdPool(float Dt);
	void TriggerCells(float Dt);
	void UpdateCells(float DtMotion, float DtEvolve);
	void UpdateAnvils(float DtMotion, float DtEvolve);
	void UpdateLightning(float Dt);
	void SpawnBolt(const FBlyskuchStormCell& C, bool bCG);
	void UpdateBolts(float Dt);
	void RebuildBoltMesh();
	void UpdateAudio(float Dt);
	void SetupPrecipitation();
	void UpdatePrecipitation(float Dt);
	void UpdateWetness(float DtEvolve);
	void UploadWetness();
	float SampleMap(const TArray<float>& M, const FVector& Location) const;

	float Sample(const TArray<float>& F, const FVector2D& P) const;
	float FreeT(float Z, float T0c) const;
	/** 0..1: how much the synoptic situation over column i allows deep convection (0 under the trade inversion) */
	float StormPotential(int32 i) const;
	float GroundZ(const FVector2D& P) const;   // m

	// ------------------------------------------------------------------ rendering
	void SetupRendering();
	bool TryApplyClouds();
	bool bCloudsApplied = false;
	bool bCloudErrorLogged = false;
	float CloudDiagTimer = 0.f;
	void Rasterize();
	void Upload();

	// products (BlyskuchWeatherProducts.cpp)
	struct FProductJob
	{
		EBlyskuchProduct Product = EBlyskuchProduct::Radar;
		int32 Scale = 0;
		int32 Target = 0;        // 0 the screen, 1/2 radar loop (scale 0/1), 3 satellite loop
		double Hours = 0.0;
		int32 Row = 0;
		int32 CoarseRow = 0;
		TArray<FBlyskuchAir> Coarse;
		TArray<uint8> Data;
	};
	void SetupProducts();
	void TickProducts(float DeltaSeconds);
	bool WorkJob(FProductJob& J, double Deadline);
	void FinishJob(FProductJob& J);
	void ShowFrame(EBlyskuchProduct Product, int32 Scale, const TArray<uint8>& Data, double Hours);
	uint8 RadarPixel(const FVector2D& P, const FBlyskuchAir& A, double H, int32 Scale) const;
	/** linear reflectivity (mm^6/m^3) of the simulated storms at Pm (m): cores, forward-flank plumes, hooks, notches */
	float StormZ(const FVector2D& Pm, double H) const;
	/** island radar site (km) and the fraction of the beam blocked by terrain per azimuth degree and 250 m range bin */
	FVector2D RadarSite = FVector2D::ZeroVector;
	TArray<float> RadarBlock;
	void SatPixel(const FVector2D& P, const FBlyskuchAir& A, double H, uint8& OutOpacity, uint8& OutIR) const;
	FBlyskuchAir CoarseAir(const FProductJob& J, const FVector2D& P) const;
	static constexpr int32 PR = 384;      // product resolution
	static constexpr int32 PC = 64;       // coarse air-mass grid of a product
	TArray<FProductJob> Jobs;
	TArray<FBlyskuchProductFrame> RadarHist[2];
	TArray<FBlyskuchProductFrame> SatHist;
	double NextRadarCap[2] = { -1e9, -1e9 };
	double NextSatCap = -1e9;
	EBlyskuchProduct ViewProduct = EBlyskuchProduct::Radar;
	int32 ViewScale = 0;
	bool bViewOpen = false;
	bool bProductLoop = true;
	float ProductLoopTimer = 0.f;
	int32 ProductLoopIndex = 0;
	float ProductLiveTimer = 0.f;
	double ProductShownHours = -1e9;
	bool bViewDirty = true;
	TArray<float> SatCov, SatTop;   // simulated map: cloud opacity / top (m), R x R

	// grid
	int32 N = 128;
	float Cell = 500.f;
	float Origin = -32000.f;
	TArray<float> Elev, Land, Barrier, SeaBreeze, OroLift;
	TArray<float> Ts, Td, Cape, Cin, Lcl, El, ZMix, CuCov, CuTop, ColdPool, Scratch, ElevGx, ElevGy;
	TArray<FBlyskuchAir> AirCol;      // synoptic air mass per column
	TArray<float> StLowCov, StLowBase, StLowTop, StHiCov, StHiBase, StHiTop, StRain;   // per column, for sampling
	int32 ColumnCursor = 0;

	// environment
	float Heating = 0.6f;          // relaxed sin(sun elevation)
	double SimTime = 0.0;          // game seconds since the start
	float MotionTime = 0.f;        // game seconds (wraps), for animation
	double StartHours = 11.0;      // game time at SimTime 0 (hours since day 1 00:00)
	float TimeScale = 1.f;
	bool bWarping = false;         // pre-simulation at start: no real-time budgets
	bool bSunLocked = false;       // -BlyskuchSunPitch: the sun stays where the command line put it
	FBlyskuchSynoptic Syn;
	double SynTimer = 1e9;
	double SynRealLast = -1.0;
	float BarrierDirDeg = 1e9f;
	float WindStrength = 1.f;      // foehn scale
	float SunLux0 = 10.f;
	FLinearColor SunColor0 = FLinearColor::White;
	FVector2D Wind0 = FVector2D(-7.f, -2.5f);   // m/s, x east y south: surface ESE
	FVector2D Wind3 = FVector2D(0.f, -12.f);    // 3 km: from S
	FVector2D Wind6 = FVector2D(8.f, -20.f);    // 6 km: from SSW
	FVector2D Wind10 = FVector2D(26.f, -10.f);  // 10 km: from WSW
	FVector2D MeanWind, RightMover, Shear06;
	float T0 = 30.5f;      // free atmosphere extrapolated to sea level, C
	float Lapse = 7e-3f;  // K/m
	float ZTrop = 12500.f;
	float Cap = 0.8f;     // inversion strength, K

	TArray<FBlyskuchStormCell> Cells;
	TArray<FBlyskuchAnvilPuff> Puffs;
	TArray<FBlyskuchBolt> Bolts;
	int32 NextId = 1;
	FRandomStream Rng;
	float LogTimer = 0.f;
	float StepAcc = 0.f;
	bool bBoltHold = false;
	bool bForcedGround = false;
	FVector2D ForcedGround = FVector2D::ZeroVector;
	float ForcedBoltTimer = 0.f;

	// rendering
	static constexpr int32 R = 256;
	TArray<FFloat16Color> MapA, MapB, MapC;
	TArray<float> RainMap;
	TArray<float> HailMap;      // largest hail falling, cm
	TArray<float> BigMap;       // 0..1 share of large drops (size sorting at the updraft edge, first drops of a storm)
	TArray<FLinearColor> Wet;   // R surface water film, G puddle fill, B rain now, A hail cover (see Tools/weather/wet.py)
	TArray<FFloat16Color> WetPacked;
	float WetUploadTimer = 0.f;
	float FogBase = -1.f;
	float HailVolume = 0.f;
	float FogNow = -1.f;
	float FogDark = 0.f;
	FLinearColor FogInscBase, FogSkyBase, FogDirBase;
	float GroundTimer = 0.f;
	float CamGroundZ = -1e7f;
	float PrecipLogTimer = 0.f;
	bool bWetUploaded = false;
	int32 WetLogCount = 0;
	float RasterTimer = 0.f;
	FVector Drift = FVector::ZeroVector;
	FVector2D StratDrift = FVector2D::ZeroVector;   // m, stratiform texture offset (no wrap)
	float SunLux = 10.f;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> TexA;
	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> TexB;
	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> TexC;
	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> ProductTex;
	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> RadarTex;   // point-sampled: the range gates stay crisp pixels
	UPROPERTY(Transient)
	TArray<TObjectPtr<UTexture2D>> GeoTex;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> CloudMID;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> BoltMID;
	UPROPERTY(Transient)
	TObjectPtr<UInstancedStaticMeshComponent> BoltMesh;
	UPROPERTY(Transient)
	TObjectPtr<UPointLightComponent> FlashLight;
	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> RainAudio;
	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> ThunderNear;
	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> ThunderFar;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> HailAudio;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMeshComponent>> RainLayers;   // near / mid / far drop boxes
	UPROPERTY(Transient)
	TArray<TObjectPtr<UMaterialInstanceDynamic>> RainMIDs;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> HailLayer;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> HailMID;
	UPROPERTY(Transient)
	TObjectPtr<UStaticMeshComponent> SplashLayer;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> SplashMID;
	UPROPERTY(Transient)
	TObjectPtr<UTextureRenderTarget2D> WetRT;
	UPROPERTY(Transient)
	TObjectPtr<class UPostProcessComponent> StormGrade;

	TWeakObjectPtr<UExponentialHeightFogComponent> Fog;
	/** the displaced ocean grid follows the camera; wave height from the wind (MPC_Ocean) */
	void UpdateOcean(float Dt);
	UPROPERTY(Transient)
	TObjectPtr<class UStaticMeshComponent> OceanNear;
	UPROPERTY(Transient)
	TObjectPtr<class UMaterialParameterCollection> OceanMPC;
	float WaveAmp = -1.f;
	FVector2D WaveDir = FVector2D(1.0, 0.3);
	FVector2D GrassWind = FVector2D(1.0, 0.0);   // m/s, near the ground at the camera
	TWeakObjectPtr<class USkyLightComponent> SkyLightC;
	TWeakObjectPtr<class USkyAtmosphereComponent> Atmo;   // greyed under a storm
	FLinearColor AtmoLumBase = FLinearColor::White;
	float AtmoAPBase = -1.f;
	float SkyBase = -1.f;
	FLinearColor SkyColorBase = FLinearColor::White;
	TWeakObjectPtr<UVolumetricCloudComponent> Clouds;
	TWeakObjectPtr<ADirectionalLight> Sun;
	float RainVolume = 0.f;
};

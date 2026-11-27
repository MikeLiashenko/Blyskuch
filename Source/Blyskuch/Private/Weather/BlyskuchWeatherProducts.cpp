// Weather products shown on the HUD: radar reflectivity, visible / infrared satellite, surface analysis.
// Inside the simulated 64 km map they are made from the storm simulation itself (rain and hail maps, cloud cover and tops);
// outside it from the synoptic model: the stratiform rain and cloud of the fronts plus convective cells drawn from noise where
// the air mass allows them (warm sector by day, cold-front lines, tropical bands).

#include "Weather/BlyskuchWeather.h"

#include "Engine/Texture2D.h"
#include "TextureResource.h"

namespace
{
	float Smooth(float E0, float E1, float X)
	{
		const float T = FMath::Clamp((X - E0) / (E1 - E0), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}
	constexpr float MapHalfKm = 32.f;
	constexpr int32 RadarFrames[2] = { 24, 24 };
	constexpr double RadarEvery[2] = { 5.0 / 60.0, 10.0 / 60.0 };
	constexpr int32 SatFrames = 32;
	constexpr double SatEvery = 0.5;
	constexpr float RadarGateKm = 0.25f;     // range bins of the blockage table
	constexpr int32 RadarBins = 240;         // 60 km
	constexpr float RadarGateShownKm = 0.5f; // the island product shows 0.5 km x 1 deg gates

	float Hash2(int32 A, int32 B)
	{
		uint32 H = uint32(A) * 0x8da6b343u ^ uint32(B) * 0xd8163841u;
		H = (H ^ (H >> 13)) * 0x85ebca6bu;
		H ^= H >> 16;
		return (H & 0xffffff) / float(0x1000000);
	}
	float ZofR(float R) { return R > 0.f ? 200.f * FMath::Pow(R, 1.6f) : 0.f; }
	float DbzOf(float Z) { return Z > 1e-3f ? 10.f * FMath::LogX(10.f, Z) : -30.f; }
	float ZofDbz(float D) { return FMath::Pow(10.f, D / 10.f); }

	FColor ToColorLinear(const FLinearColor& C) { return C.ToFColor(true); }

	/** NWS-style reflectivity colours */
	FLinearColor DbzColor(float Dbz)
	{
		struct FStop { float D; FLinearColor C; };
		static const FStop Stops[] = {
			{ 5.f, FLinearColor(0.02f, 0.55f, 0.6f) },
			{ 10.f, FLinearColor(0.0f, 0.45f, 0.9f) },
			{ 15.f, FLinearColor(0.02f, 0.1f, 0.85f) },
			{ 20.f, FLinearColor(0.02f, 0.9f, 0.05f) },
			{ 25.f, FLinearColor(0.0f, 0.72f, 0.0f) },
			{ 30.f, FLinearColor(0.0f, 0.5f, 0.0f) },
			{ 35.f, FLinearColor(1.0f, 0.95f, 0.0f) },
			{ 40.f, FLinearColor(0.9f, 0.72f, 0.0f) },
			{ 45.f, FLinearColor(1.0f, 0.55f, 0.0f) },
			{ 50.f, FLinearColor(1.0f, 0.0f, 0.0f) },
			{ 55.f, FLinearColor(0.8f, 0.0f, 0.0f) },
			{ 60.f, FLinearColor(0.6f, 0.0f, 0.05f) },
			{ 65.f, FLinearColor(1.0f, 0.0f, 1.0f) },
			{ 70.f, FLinearColor(0.6f, 0.35f, 0.8f) },
			{ 75.f, FLinearColor(1.0f, 1.0f, 1.0f) },
		};
		if (Dbz <= Stops[0].D) return Stops[0].C;
		for (int32 k = 1; k < UE_ARRAY_COUNT(Stops); ++k)
		{
			if (Dbz < Stops[k].D)
			{
				// stepped like a real colour table, with a soft edge
				const float T = Smooth(0.75f, 1.f, (Dbz - Stops[k - 1].D) / (Stops[k].D - Stops[k - 1].D));
				return FMath::Lerp(Stops[k - 1].C, Stops[k].C, T);
			}
		}
		return Stops[UE_ARRAY_COUNT(Stops) - 1].C;
	}

	/** enhanced infrared: grey for warm tops, colours for the cold tops of thunderstorms */
	FLinearColor IRColor(float T)
	{
		const float G = FMath::Clamp((32.f - T) / 75.f, 0.f, 1.f);
		FLinearColor C(G, G, G);
		if (T < -40.f)
		{
			struct FStop { float T; FLinearColor C; };
			static const FStop Stops[] = {
				{ -40.f, FLinearColor(0.55f, 0.75f, 0.95f) },
				{ -50.f, FLinearColor(0.1f, 0.3f, 0.95f) },
				{ -56.f, FLinearColor(0.1f, 0.8f, 0.2f) },
				{ -62.f, FLinearColor(1.f, 0.9f, 0.1f) },
				{ -68.f, FLinearColor(1.f, 0.25f, 0.05f) },
				{ -74.f, FLinearColor(0.45f, 0.f, 0.f) },
				{ -80.f, FLinearColor(0.05f, 0.05f, 0.05f) },
				{ -86.f, FLinearColor(1.f, 1.f, 1.f) },
			};
			C = Stops[UE_ARRAY_COUNT(Stops) - 1].C;
			for (int32 k = 1; k < UE_ARRAY_COUNT(Stops); ++k)
			{
				if (T > Stops[k].T)
				{
					C = FMath::Lerp(Stops[k - 1].C, Stops[k].C, (Stops[k - 1].T - T) / (Stops[k - 1].T - Stops[k].T));
					break;
				}
			}
		}
		return C;
	}
}

float ABlyskuchWeather::ProductWindowKm(int32 Scale)
{
	static const float W[3] = { 64.f, 640.f, 3200.f };   // the island radar covers the simulated map
	return W[FMath::Clamp(Scale, 0, 2)];
}

// ============================================================================================ setup
void ABlyskuchWeather::SetupProducts()
{
	auto MakeTex = [this](int32 Size)
	{
		UTexture2D* T = UTexture2D::CreateTransient(Size, Size, PF_B8G8R8A8);
		T->SRGB = true;
		T->Filter = TF_Bilinear;
		T->AddressX = TA_Clamp;
		T->AddressY = TA_Clamp;
		T->UpdateResource();
		return T;
	};
	ProductTex = MakeTex(PR);
	RadarTex = MakeTex(PR);
	RadarTex->Filter = TF_Nearest;
	RadarTex->UpdateResource();
	// the island radar sits on Storm Ridge in the middle of the map (a 30 m tower); terrain that rises above the 0.5 deg
	// beam blocks part of it and leaves a weak wedge behind the peaks
	{
		// on the highest point of the ridge within 8 km of the map centre
		float Best = -1e9f;
		for (float y = -8.f; y <= 8.f; y += 0.25f)
			for (float x = -8.f; x <= 8.f; x += 0.25f)
			{
				const float E = Sample(Elev, FVector2D(x, y) * 1000.0);
				if (x * x + y * y < 64.f && E > Best) { Best = E; RadarSite = FVector2D(x, y); }
			}
		const float H0 = Best + 30.f;
		RadarBlock.SetNumZeroed(360 * RadarBins);
		for (int32 Az = 0; Az < 360; ++Az)
		{
			const float Ar = FMath::DegreesToRadians(Az + 0.5f);
			const FVector2D Dir(FMath::Sin(Ar), -FMath::Cos(Ar));
			float MaxAng = -10.f;
			for (int32 b = 0; b < RadarBins; ++b)
			{
				const float Rk = (b + 0.5f) * RadarGateKm;
				const FVector2D Pk = RadarSite + Dir * Rk;
				if (FMath::Abs(Pk.X) < MapHalfKm && FMath::Abs(Pk.Y) < MapHalfKm)
				{
					const float Z = Sample(Elev, Pk * 1000.0) - Rk * Rk * 1000.f / (2.f * 8495.f);   // 4/3 earth radius
					MaxAng = FMath::Max(MaxAng, FMath::RadiansToDegrees(FMath::Atan2(Z - H0, Rk * 1000.f)));
				}
				RadarBlock[Az * RadarBins + b] = 0.7f * Smooth(0.6f, 4.f, MaxAng);   // higher tilts fill in behind the peaks
			}
		}
	}
	// base maps: sea and the fictional coasts around the island
	const double Tstart = FPlatformTime::Seconds();
	GeoTex.Reset();
	for (int32 Scale = 0; Scale < 3; ++Scale)
	{
		UTexture2D* T = MakeTex(PR);
		const float W = ProductWindowKm(Scale);
		TArray<FColor> Px;
		Px.SetNumUninitialized(PR * PR);
		for (int32 y = 0; y < PR; ++y)
			for (int32 x = 0; x < PR; ++x)
			{
				const FVector2D P(-W * 0.5f + (x + 0.5f) * W / PR, -W * 0.5f + (y + 0.5f) * W / PR);
				float L;
				float Hgt = 0.f;
				if (FMath::Abs(P.X) < MapHalfKm && FMath::Abs(P.Y) < MapHalfKm)
				{
					L = Sample(Land, P * 1000.0);
					Hgt = Sample(Elev, P * 1000.0);
				}
				else
				{
					L = Syn.GeoLand(P);
					Hgt = 400.f * FBlyskuchSynoptic::Fbm(float(P.X) / 90.f, float(P.Y) / 90.f, 9.f, 4);
				}
				const float Nz = FBlyskuchSynoptic::Fbm(float(P.X) / (W * 0.05f), float(P.Y) / (W * 0.05f), 2.f, 3);
				const FLinearColor Sea = FMath::Lerp(FLinearColor(0.012f, 0.04f, 0.085f), FLinearColor(0.02f, 0.075f, 0.12f), Nz);
				FLinearColor Ground = FMath::Lerp(FLinearColor(0.07f, 0.12f, 0.05f), FLinearColor(0.16f, 0.15f, 0.09f), Nz);
				Ground = FMath::Lerp(Ground, FLinearColor(0.22f, 0.2f, 0.17f), FMath::Clamp(Hgt / 1500.f, 0.f, 1.f));
				Px[y * PR + x] = ToColorLinear(FMath::Lerp(Sea, Ground, FMath::Clamp(L, 0.f, 1.f)));
			}
		uint8* Data = static_cast<uint8*>(FMemory::Malloc(Px.Num() * 4));
		FMemory::Memcpy(Data, Px.GetData(), Px.Num() * 4);
		T->UpdateTextureRegions(0, 1, new FUpdateTextureRegion2D(0, 0, 0, 0, PR, PR), PR * 4, 4, Data,
			[](uint8* D, const FUpdateTextureRegion2D* Rg) { FMemory::Free(D); delete Rg; });
		GeoTex.Add(T);
	}
	UE_LOG(LogTemp, Display, TEXT("weather products: base maps in %.2f s"), FPlatformTime::Seconds() - Tstart);
}

void ABlyskuchWeather::SetProductView(EBlyskuchProduct Product, int32 Scale, bool bOpen)
{
	Scale = FMath::Clamp(Scale, 0, 2);
	if (Product != ViewProduct || Scale != ViewScale || bOpen != bViewOpen)
	{
		ViewProduct = Product;
		ViewScale = Scale;
		bViewOpen = bOpen;
		bViewDirty = true;
		ProductShownHours = -1e9;
		ProductLoopIndex = 0;
		ProductLoopTimer = 0.f;
		Jobs.RemoveAll([](const FProductJob& J) { return J.Target == 0; });
	}
}

bool ABlyskuchWeather::ProductHasLoop() const
{
	if (ViewProduct == EBlyskuchProduct::Radar && ViewScale <= 1)
	{
		return RadarHist[ViewScale].Num() >= 2;
	}
	if ((ViewProduct == EBlyskuchProduct::SatVis || ViewProduct == EBlyskuchProduct::SatIR) && ViewScale == 2)
	{
		return SatHist.Num() >= 2;
	}
	return false;
}

// ============================================================================================ tick
void ABlyskuchWeather::TickProducts(float DeltaSeconds)
{
	const double H = GetGameHours();
	auto Pending = [this](int32 Target) { return Jobs.ContainsByPredicate([Target](const FProductJob& J) { return J.Target == Target; }); };
	auto Queue = [this](EBlyskuchProduct P, int32 Scale, int32 Target, double At)
	{
		FProductJob J;
		J.Product = P;
		J.Scale = Scale;
		J.Target = Target;
		J.Hours = At;
		if (Target == 0) Jobs.Insert(MoveTemp(J), 0);
		else Jobs.Add(MoveTemp(J));
	};
	// loops: frames on a fixed schedule (skipped in fast-forward when the previous one is still being made)
	for (int32 s = 0; s < 2; ++s)
	{
		if (H >= NextRadarCap[s])
		{
			if (!Pending(1 + s)) Queue(EBlyskuchProduct::Radar, s, 1 + s, H);
			NextRadarCap[s] = (FMath::FloorToDouble(H / RadarEvery[s]) + 1.0) * RadarEvery[s];
		}
	}
	if (H >= NextSatCap)
	{
		if (!Pending(3)) Queue(EBlyskuchProduct::SatIR, 2, 3, H);
		NextSatCap = (FMath::FloorToDouble(H / SatEvery) + 1.0) * SatEvery;
	}

	if (bViewOpen)
	{
		if (IsProductLoop())
		{
			const TArray<FBlyskuchProductFrame>& Hist = ViewProduct == EBlyskuchProduct::Radar ? RadarHist[ViewScale] : SatHist;
			ProductLoopTimer += DeltaSeconds;
			const float Hold = ProductLoopIndex >= Hist.Num() - 1 ? 1.4f : 0.14f;
			if (ProductLoopTimer >= Hold || bViewDirty)
			{
				ProductLoopTimer = 0.f;
				ProductLoopIndex = bViewDirty ? 0 : (ProductLoopIndex + 1) % Hist.Num();
				bViewDirty = false;
				ShowFrame(ViewProduct, ViewScale, Hist[ProductLoopIndex].Data, Hist[ProductLoopIndex].Hours);
			}
		}
		else
		{
			ProductLiveTimer += DeltaSeconds;
			const float Every = ViewScale == 0 ? 1.f : 4.f;
			if ((bViewDirty || ProductLiveTimer >= Every) && !Pending(0))
			{
				bViewDirty = false;
				ProductLiveTimer = 0.f;
				Queue(ViewProduct == EBlyskuchProduct::SatVis ? EBlyskuchProduct::SatIR : ViewProduct, ViewScale, 0, H);
			}
		}
	}
	// a few milliseconds of product work per frame
	const double Deadline = FPlatformTime::Seconds() + (bViewOpen ? 0.006 : 0.0025);
	while (Jobs.Num() > 0 && FPlatformTime::Seconds() < Deadline)
	{
		if (WorkJob(Jobs[0], Deadline))
		{
			FProductJob Done = MoveTemp(Jobs[0]);
			Jobs.RemoveAt(0);
			FinishJob(Done);
		}
	}
}

FBlyskuchAir ABlyskuchWeather::CoarseAir(const FProductJob& J, const FVector2D& P) const
{
	const float W = ProductWindowKm(J.Scale);
	const float Gs = W / (PC - 1);
	const float fx = FMath::Clamp(float(P.X + W * 0.5f) / Gs, 0.f, PC - 1.001f);
	const float fy = FMath::Clamp(float(P.Y + W * 0.5f) / Gs, 0.f, PC - 1.001f);
	const int32 ix = int32(fx), iy = int32(fy);
	const float u = fx - ix, v = fy - iy;
	const FBlyskuchAir& A = J.Coarse[iy * PC + ix];
	const FBlyskuchAir& B = J.Coarse[iy * PC + ix + 1];
	const FBlyskuchAir& C = J.Coarse[(iy + 1) * PC + ix];
	const FBlyskuchAir& D = J.Coarse[(iy + 1) * PC + ix + 1];
	FBlyskuchAir O;
	constexpr int32 NF = offsetof(FBlyskuchAir, Sector) / sizeof(float);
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
	return O;
}

bool ABlyskuchWeather::WorkJob(FProductJob& J, double Deadline)
{
	const float W = ProductWindowKm(J.Scale);
	if (J.Coarse.Num() == 0)
	{
		J.Coarse.SetNum(PC * PC);
		const int32 Bpp = J.Product == EBlyskuchProduct::Radar ? 1 : J.Product == EBlyskuchProduct::Synoptic ? 4 : 2;
		J.Data.SetNumZeroed(PR * PR * Bpp);
	}
	while (FPlatformTime::Seconds() < Deadline)
	{
		if (J.CoarseRow < PC)
		{
			const int32 y = J.CoarseRow++;
			for (int32 x = 0; x < PC; ++x)
			{
				const FVector2D P(-W * 0.5f + x * W / (PC - 1), -W * 0.5f + y * W / (PC - 1));
				J.Coarse[y * PC + x] = Syn.Air(P);
			}
			continue;
		}
		if (J.Row >= PR)
		{
			return true;
		}
		const int32 y = J.Row++;
		for (int32 x = 0; x < PR; ++x)
		{
			const FVector2D P(-W * 0.5f + (x + 0.5f) * W / PR, -W * 0.5f + (y + 0.5f) * W / PR);
			const int32 i = y * PR + x;
			const FBlyskuchAir A = CoarseAir(J, P);
			if (J.Product == EBlyskuchProduct::Radar)
			{
				J.Data[i] = RadarPixel(P, A, J.Hours, J.Scale);
			}
			else if (J.Product == EBlyskuchProduct::Synoptic)
			{
				// surface analysis: isobars every 4 hPa over shaded air masses and precipitation
				const float Px = W / PR;
				const float Pr = A.Pressure;
				const float Gr = FMath::Abs(CoarseAir(J, P + FVector2D(Px, 0)).Pressure - Pr) + FMath::Abs(CoarseAir(J, P + FVector2D(0, Px)).Pressure - Pr);
				const float Dist = FMath::Abs(Pr / 4.f - FMath::RoundToFloat(Pr / 4.f)) * 4.f;
				const float Line = FMath::Clamp(1.f - Dist / FMath::Max(Gr * 1.1f, 1e-3f), 0.f, 1.f);
				FLinearColor Tint(0, 0, 0, 0);
				switch (A.Sector)
				{
				case EBlyskuchSector::WarmSector: Tint = FLinearColor(0.9f, 0.3f, 0.15f, 0.2f); break;
				case EBlyskuchSector::ColdAir: Tint = FLinearColor(0.2f, 0.45f, 1.f, 0.18f); break;
				case EBlyskuchSector::CoolAir: Tint = FLinearColor(0.55f, 0.6f, 0.75f, 0.14f); break;
				case EBlyskuchSector::Core: Tint = FLinearColor(0.6f, 0.3f, 0.8f, 0.18f); break;
				case EBlyskuchSector::Tropical: Tint = FLinearColor(0.95f, 0.6f, 0.1f, 0.2f); break;
				default: break;
				}
				const float RainA = FMath::Clamp(A.Rain / 3.f + A.ConvForced * 0.6f, 0.f, 1.f) * 0.35f;
				FLinearColor C = FMath::Lerp(FLinearColor(Tint.R, Tint.G, Tint.B), FLinearColor(0.1f, 0.8f, 0.25f), RainA / FMath::Max(Tint.A + RainA, 1e-3f));
				float Al = 1.f - (1.f - Tint.A) * (1.f - RainA);
				C = FMath::Lerp(C, FLinearColor(0.95f, 0.95f, 1.f), Line);
				Al = 1.f - (1.f - Al) * (1.f - 0.85f * Line);
				const FColor Fc = FLinearColor(C.R, C.G, C.B, Al).ToFColor(false);
				J.Data[i * 4 + 0] = Fc.B; J.Data[i * 4 + 1] = Fc.G; J.Data[i * 4 + 2] = Fc.R; J.Data[i * 4 + 3] = Fc.A;
			}
			else
			{
				SatPixel(P, A, J.Hours, J.Data[i * 2], J.Data[i * 2 + 1]);
			}
		}
	}
	return J.Row >= PR;
}

void ABlyskuchWeather::FinishJob(FProductJob& J)
{
	J.Coarse.Empty();
	if (J.Target == 0)
	{
		if (bViewOpen && J.Scale == ViewScale && !IsProductLoop())
		{
			ShowFrame(ViewProduct, J.Scale, J.Data, J.Hours);
		}
		return;
	}
	TArray<FBlyskuchProductFrame>& Hist = J.Target == 3 ? SatHist : RadarHist[J.Target - 1];
	const int32 Max = J.Target == 3 ? SatFrames : RadarFrames[J.Target - 1];
	FBlyskuchProductFrame F;
	F.Hours = J.Hours;
	F.Data = MoveTemp(J.Data);
	Hist.Add(MoveTemp(F));
	while (Hist.Num() > Max)
	{
		Hist.RemoveAt(0);
	}
	if (bViewOpen && IsProductLoop() && ((J.Target == 3) == (ViewProduct != EBlyskuchProduct::Radar)) && (J.Target == 3 || J.Target - 1 == ViewScale))
	{
		ProductLoopIndex = FMath::Min(ProductLoopIndex, Hist.Num() - 1);
	}
}

// ============================================================================================ pixels
float ABlyskuchWeather::StormZ(const FVector2D& Pm, double H) const
{
	float Z = 0.f;
	const float Tm = float(H) * 3600.f;
	for (const FBlyskuchStormCell& C : Cells)
	{
		if (C.Rain < 0.3f && C.Top - C.Base < 2500.f)
		{
			continue;   // a growing cumulus: no precipitation echo yet
		}
		const FVector2D D = Pm - C.Pos;
		const float Reach = C.bSupercell ? 28000.f : 13000.f;
		if (D.SizeSquared() > double(Reach) * Reach)
		{
			continue;
		}
		const FVector2D Rel = Wind10 - C.Vel;   // storm-relative upper wind: where the precipitation is carried
		const FVector2D RC = C.RainCentre(Rel);
		FVector2D F = RC - C.Pos;
		F = F.SizeSquared() > 1.0 ? F.GetSafeNormal() : (Rel.SizeSquared() > 0.01 ? Rel.GetSafeNormal() : FVector2D(1.0, 0.0));
		const FVector2D Rt(-F.Y, F.X);                     // to the right of the downshear direction
		const float a0 = float(FVector2D::DotProduct(D, F)) / 1000.f;    // km downshear of the updraft
		const float b0 = float(FVector2D::DotProduct(D, Rt)) / 1000.f;   // km to the right
		const float Sd = C.Id * 7.31f;
		// warp the frame so no storm is a clean oval: bulges, lobes and notches that evolve with the storm
		const float Wa = FBlyskuchSynoptic::Fbm(a0 / 3.5f + Sd, b0 / 3.5f + 3.f, Tm / 2400.f, 3) - 0.5f;
		const float Wb = FBlyskuchSynoptic::Fbm(a0 / 3.5f - 9.f, b0 / 3.5f + Sd, Tm / 2400.f, 3) - 0.5f;
		const float a = a0 + 3.2f * Wa, b = b0 + 2.6f * Wb;
		const float ac = float(FVector2D::DotProduct(RC - C.Pos, F)) / 1000.f;
		const float da = a - ac;
		// texture that travels with the storm: a lumpy core, ragged edges
		const float N1 = FBlyskuchSynoptic::Fbm(a / 2.2f + Sd, b / 2.2f, Tm / 1500.f, 3) - 0.5f;
		const float N2 = FBlyskuchSynoptic::Noise3(a / 0.7f - Sd, b / 0.7f, Tm / 600.f) - 0.5f;
		const float Life = 1.f - 0.5f * C.Decay;
		const float Peak = (10.f * FMath::LogX(10.f, ZofR(FMath::Max(C.Rain, 1.f)))) * Life + 3.f;
		float Zc = 0.f;
		auto Add = [&Zc](float Dbz) { if (Dbz > 0.f) Zc += ZofDbz(Dbz); };
		if (C.bSupercell)
		{
			// forward-flank core and the precipitation plume carried downshear by the anvil winds;
			// the inflow (right) side has a sharp edge, the left side spreads
			const float SigA = da < 0.f ? 2.2f : 3.2f;
			const float SigB = b > 0.f ? 1.6f : 2.7f;
			Add(Peak - 8.f * (FMath::Square(da / SigA) + FMath::Square(b / SigB)) + 12.f * N1 + 3.f * N2);
			if (da > 0.f)
			{
				const float L = 22.f * Life;
				const float Wd = 2.4f + 0.3f * da;
				Add(42.f - 1.f * da - 8.f * FMath::Square(b / (b > 0.f ? Wd * 0.55f : Wd)) - 30.f * Smooth(0.5f * L, L, da) + 14.f * N1 + 3.f * N2);
			}
			// hook echo: rear-flank precipitation wrapping cyclonically around the mesocyclone
			{
				const float Th = FMath::Atan2(b0, a0);            // 0 downshear, -pi/2 left, +pi/2 right, pi rear
				const float Rr = FMath::Sqrt(a0 * a0 + b0 * b0);
				float U = -(Th + PI * 0.55f);                    // 0 where the hook leaves the core on the left side
				while (U < 0.f) U += 2.f * PI;
				const float Span = PI * 1.35f;                    // left -> rear -> right of the updraft
				if (U < Span)
				{
					const float T = U / Span;
					const float Rad = FMath::Lerp(3.4f, 1.2f, T * T);    // the tip curls inwards
					const float Wh = FMath::Lerp(1.1f, 0.5f, T);
					const float Str = FMath::Clamp(0.55f + C.Rotation, 0.55f, 1.f);
					Add((52.f - 14.f * T) * Str - 7.f * FMath::Square((Rr - Rad) / Wh) + 5.f * N2 + 5.f * N1);
				}
			}
			if (C.Hail > 0.5f)
			{
				// hail core on the edge of the precipitation next to the updraft
				Add(56.f + 4.f * FMath::Min(C.Hail, 5.f) - 5.f * (FMath::Square(a - ac * 0.5f) + FMath::Square(b + 0.2f)) + 3.f * N2);
			}
		}
		else
		{
			// ordinary / multicell storm: an oval core stretched downshear, a ragged stratiform tail as it ages
			const float Sc = FMath::Clamp(C.Radius / 1500.f, 0.7f, 1.6f);
			const float SigA = (da < 0.f ? 1.5f : 2.2f + 2.5f * C.Decay) * Sc;
			const float SigB = (1.4f + 1.2f * C.Decay) * Sc;
			Add(Peak - 8.f * (FMath::Square(da / SigA) + FMath::Square(b / SigB)) + 14.f * N1 + 3.f * N2);
			// younger cells of the cluster on the flank (multicell): small cores that come and go
			for (int32 k = 0; k < 2; ++k)
			{
				const float Hx = Hash2(C.Id, k) - 0.5f, Hy = Hash2(C.Id + 77, k) - 0.5f;
				const float Ph = FMath::Frac(Tm / 2700.f + Hash2(C.Id, k + 9));
				const float Gate = FMath::Sin(PI * Ph);
				const float pa = ac - 2.5f + 3.f * Hx, pb = 3.2f * (Hy > 0.f ? 1.f : -1.f) + 1.5f * Hy;
				Add((Peak - 10.f) * Gate - 9.f * (FMath::Square((a - pa) / 1.3f) + FMath::Square((b - pb) / 1.1f)) + 6.f * N2);
			}
			if (C.Decay > 0.2f || C.Age > 2400.f)
			{
				Add(30.f - 6.f * (FMath::Square((da - 3.f) / 4.5f) + FMath::Square(b / 3.f)) + 12.f * N1 + 3.f * N2);
			}
			if (C.Hail > 0.5f)
			{
				Add(53.f + 4.f * FMath::Min(C.Hail, 4.f) - 6.f * (da * da + b * b) + 3.f * N2);
			}
		}
		if (Zc > 0.f && (C.bSupercell || C.Rotation > 0.3f))
		{
			// weak-echo notch where the updraft is too strong for rain to fall out
			const float Dn = FMath::Square(a - 0.3f) + FMath::Square(b - 0.7f);
			Zc *= ZofDbz(-24.f * FMath::Exp(-Dn / 1.2f) * FMath::Clamp(C.W / 25.f, 0.f, 1.f));
		}
		Z += Zc;
	}
	return Z;
}

uint8 ABlyskuchWeather::RadarPixel(const FVector2D& Pin, const FBlyskuchAir& A, double H, int32 Scale) const
{
	FVector2D P = Pin;
	float Block = 0.f;
	int32 GateA = 0, GateR = 0;
	if (Scale == 0)
	{
		// polar range gates: every pixel of a gate shows the value at its centre
		const FVector2D D = P - RadarSite;
		const float Rk = float(D.Size());
		if (Rk < 1.2f)
		{
			return 0;   // cone of silence over the radar
		}
		float Az = FMath::RadiansToDegrees(FMath::Atan2(float(D.X), float(-D.Y)));
		if (Az < 0.f) Az += 360.f;
		GateA = FMath::Clamp(int32(Az), 0, 359);
		GateR = int32(Rk / RadarGateShownKm);
		const float Ag = FMath::DegreesToRadians(GateA + 0.5f);
		const float Rg = (GateR + 0.5f) * RadarGateShownKm;
		P = RadarSite + FVector2D(FMath::Sin(Ag), -FMath::Cos(Ag)) * Rg;
		const int32 Bin = FMath::Min(int32(Rg / RadarGateKm), RadarBins - 1);
		Block = RadarBlock.IsValidIndex(GateA * RadarBins + Bin) ? RadarBlock[GateA * RadarBins + Bin] : 0.f;
	}
	const bool bInside = FMath::Abs(P.X) < MapHalfKm && FMath::Abs(P.Y) < MapHalfKm;
	const FVector2D Q = P - Wind6 * (3.6 * H);   // cells and bands drift with the steering flow
	float Z = 0.f, Hail = 0.f;
	// stratiform rain of the fronts in bands
	if (A.Rain > 0.03f)
	{
		const float Nb = FBlyskuchSynoptic::Fbm(float(Q.X) / 22.f, float(Q.Y) / 22.f, float(H) / 3.f, 3);
		const float Nf = FBlyskuchSynoptic::Fbm(float(Q.X) / 3.f + 5.f, float(Q.Y) / 3.f, float(H) / 0.7f, 2);
		Z += ZofR(A.Rain * 1.9f * Smooth(0.3f, 0.8f, Nb) * FMath::Lerp(0.5f, 1.5f, Nf));
	}
	if (bInside)
	{
		const FVector2D Pm = P * 1000.0;
		if (Scale == 0)
		{
			Z += StormZ(Pm, H);
			// gust front: the leading edge of the storm outflow shows as a thin line of weak echo (dust, insects)
			const float Cp = Sample(ColdPool, Pm);
			const float Gx = (Sample(ColdPool, Pm + FVector2D(400, 0)) - Sample(ColdPool, Pm - FVector2D(400, 0))) / 800.f;
			const float Gy = (Sample(ColdPool, Pm + FVector2D(0, 400)) - Sample(ColdPool, Pm - FVector2D(0, 400))) / 800.f;
			const float Gr = FMath::Sqrt(Gx * Gx + Gy * Gy);
			if (Gr > 6e-5f)
			{
				// only the fresh outflow ahead of a raining storm
				float Near = 0.f;
				for (const FBlyskuchStormCell& Cl : Cells)
				{
					if (Cl.Rain < 15.f) continue;
					const FVector2D Dc = Pm - Cl.Pos;
					const float Ahead = float(FVector2D::DotProduct(Dc, Cl.Vel.GetSafeNormal()));
					Near = FMath::Max(Near, (1.f - Smooth(9000.f, 16000.f, float(Dc.Size()))) * Smooth(-3000.f, 2000.f, Ahead));
				}
				const float Dist = (Cp - 0.6f) / Gr;   // m from the 0.6 K isoline
				const float Brk = FBlyskuchSynoptic::Noise3(float(Pm.X) / 2500.f, float(Pm.Y) / 2500.f, float(H) * 2.f);
				const float Fl = FMath::Exp(-FMath::Square(Dist / 380.f)) * Near * Smooth(0.3f, 0.6f, Brk);
				if (Fl > 0.05f) Z += ZofDbz(6.f + 10.f * Fl + 4.f * (Hash2(GateA * 7, GateR) - 0.5f));
			}
			// ground clutter close to the radar
			const float Rk = float((P - RadarSite).Size());
			if (Rk < 6.f && Sample(Land, Pm) > 0.5f)
			{
				const float Hc = Hash2(GateA, GateR * 3 + 1);
				if (Hc > 0.95f + 0.007f * Rk) Z += ZofDbz(8.f + 18.f * (Hc - 0.95f) / 0.05f);
			}
		}
		else
		{
			const FVector L(P.X * 100000.0, P.Y * 100000.0, 0.0);
			Z += ZofR(SampleMap(RainMap, L));
			Hail = SampleMap(HailMap, L);
		}
	}
	else
	{
		// convective cells drawn from noise where the air mass allows them
		const float Heat = FMath::Max(0.f, FMath::Sin(FMath::DegreesToRadians(SolarElevation(H, float(P.X)))));
		const float Pot = FMath::Clamp(A.ConvForced + A.ConvDay * Heat * 1.25f, 0.f, 1.f);
		if (Pot > 0.04f)
		{
			// warp the noise so the cells are not round bull's-eyes
			const float Wx = FBlyskuchSynoptic::Noise3(float(Q.X) / 7.f + 11.f, float(Q.Y) / 7.f, float(H) / 0.8f) - 0.5f;
			const float Wy = FBlyskuchSynoptic::Noise3(float(Q.X) / 7.f - 23.f, float(Q.Y) / 7.f, float(H) / 0.8f) - 0.5f;
			const float Qx = float(Q.X) + 9.f * Wx, Qy = float(Q.Y) + 9.f * Wy;
			const float C1 = FBlyskuchSynoptic::Noise3(Qx / 11.f, Qy / 11.f, float(H) / 1.1f);
			const float C2 = FBlyskuchSynoptic::Noise3(Qx / 4.f + 50.f, Qy / 4.f, float(H) / 0.45f);
			const float C3 = FBlyskuchSynoptic::Noise3(Qx / 1.3f - 20.f, Qy / 1.3f, float(H) / 0.3f);
			const float CellV = 0.66f * C1 + 0.24f * C2 + 0.1f * C3;
			// a few percent of the area even on a strong day: scattered cells, lines where the cold front forces them
			const float Core = (CellV - (1.f - 0.3f * Pot)) / (0.3f * Pot);
			if (Core > -0.3f)
			{
				Z += ZofDbz(20.f + 45.f * Core);   // a halo of light rain, then the core
				if (Core > 0.85f) Hail = (Core - 0.85f) * 20.f * Pot;
			}
		}
	}
	float Dbz = DbzOf(Z);
	if (Hail > 0.3f) Dbz = FMath::Max(Dbz, 55.f + 4.5f * Hail);
	if (Scale == 0)
	{
		Dbz += 2.4f * (Hash2(GateA + 1000, GateR) - 0.5f);           // gate-to-gate fluctuation of a real measurement
		if (Block > 0.f) Dbz = Block > 0.95f ? -30.f : Dbz + 10.f * FMath::LogX(10.f, 1.f - Block);
	}
	return Dbz < 5.f ? 0 : uint8(FMath::Clamp(Dbz, 5.f, 80.f));
}

void ABlyskuchWeather::SatPixel(const FVector2D& P, const FBlyskuchAir& A, double H, uint8& OutOpacity, uint8& OutIR) const
{
	float Cov = 0.f, Top = 0.f;
	if (FMath::Abs(P.X) < MapHalfKm && FMath::Abs(P.Y) < MapHalfKm)
	{
		const FVector L(P.X * 100000.0, P.Y * 100000.0, 0.0);
		Cov = SampleMap(SatCov, L);
		Top = SampleMap(SatTop, L);
	}
	else
	{
		const FVector2D Q = P - Wind6 * (3.6 * H);
		const FVector2D Qh = P - Wind10 * (3.6 * H);
		const float Tex = FBlyskuchSynoptic::Fbm(float(Q.X) / 40.f, float(Q.Y) / 40.f, float(H) / 4.f, 4);
		// cirrus is fibrous: streaks stretched along the upper wind
		const FVector2D Wd = Wind10.GetSafeNormal();
		const float Along = float(FVector2D::DotProduct(Qh, Wd)), Across = float(Wd.X * Qh.Y - Wd.Y * Qh.X);
		const float Fib = FBlyskuchSynoptic::Fbm(Along / 120.f, Across / 18.f, float(H) / 6.f, 4);
		const float Low = FMath::Clamp(A.LowCov * FMath::Lerp(0.6f, 1.3f, Tex), 0.f, 1.f);
		const float Hi = FMath::Clamp(A.HiCov * FMath::Lerp(0.35f, 1.4f, Fib), 0.f, 1.f);
		const float Heat = FMath::Max(0.f, FMath::Sin(FMath::DegreesToRadians(SolarElevation(H, float(P.X)))));
		const float Pot = FMath::Clamp(A.ConvForced + A.ConvDay * Heat * 1.25f, 0.f, 1.f);
		float Anv = 0.f;
		if (Pot > 0.04f)
		{
			// anvils: wider than the rain cores, smeared downwind
			const float C1 = FBlyskuchSynoptic::Noise3(float(Q.X) / 13.f, float(Q.Y) / 13.f, float(H) / 1.1f);
			const float C3 = FBlyskuchSynoptic::Noise3(float(Qh.X) / 26.f + 9.f, float(Qh.Y) / 26.f, float(H) / 1.8f);
			const float CellV = 0.6f * C1 + 0.4f * C3;
			Anv = FMath::Clamp((CellV - (1.f - 0.75f * Pot)) / 0.18f, 0.f, 1.f);
		}
		// cumulus: by day over land, fields of cells over the sea in cool air, trade-wind cumulus
		const float LandF = Syn.GeoLand(P);
		const float CuN = FBlyskuchSynoptic::Noise3(float(Q.X) / 3.5f, float(Q.Y) / 3.5f, float(H) / 0.7f);
		float Cu = LandF * Heat * 0.55f * (1.f - A.Subsidence);
		if (A.Sector == EBlyskuchSector::ColdAir) Cu = FMath::Max(Cu, (1.f - LandF) * 0.55f);
		else Cu = FMath::Max(Cu, (1.f - LandF) * 0.2f * (1.f - A.Subsidence));
		Cu = FMath::Clamp((CuN - (1.f - Cu)) / 0.25f, 0.f, 1.f) * 0.8f;
		Cov = 1.f - (1.f - Low) * (1.f - 0.85f * Hi) * (1.f - Anv) * (1.f - Cu);
		if (Cu > 0.2f) Top = 2500.f;
		if (Low > 0.2f) Top = FMath::Max(Top, A.LowTop);
		if (Hi > 0.2f) Top = FMath::Max(Top, A.HiTop);
		if (Anv > 0.2f) Top = FMath::Max(Top, 12500.f + 2500.f * Pot);
	}
	OutOpacity = uint8(FMath::Clamp(Cov, 0.f, 1.f) * 255.f);
	if (Cov < 0.08f || Top <= 0.f)
	{
		OutIR = 0;
	}
	else
	{
		const float T = 30.f - 6.5f * FMath::Min(Top, 16000.f) / 1000.f;
		OutIR = uint8(FMath::Clamp((40.f - T) / 0.5f, 1.f, 255.f));
	}
}

// ============================================================================================ colours
void ABlyskuchWeather::ShowFrame(EBlyskuchProduct Product, int32 Scale, const TArray<uint8>& Data, double Hours)
{
	if (!ProductTex)
	{
		return;
	}
	TArray<FColor> Px;
	Px.SetNumZeroed(PR * PR);
	const float W = ProductWindowKm(Scale);
	if (Product == EBlyskuchProduct::Synoptic && Data.Num() == PR * PR * 4)
	{
		FMemory::Memcpy(Px.GetData(), Data.GetData(), PR * PR * 4);
	}
	else if (Product == EBlyskuchProduct::Radar && Data.Num() == PR * PR)
	{
		for (int32 i = 0; i < PR * PR; ++i)
		{
			if (Data[i] > 0)
			{
				FLinearColor C = DbzColor(Data[i]);
				C.A = Data[i] < 12 ? 0.55f : 0.88f;
				Px[i] = C.ToFColor(false);
			}
		}
	}
	else if (Data.Num() == PR * PR * 2)
	{
		// day and night across the window: local solar time changes with longitude
		TArray<float> Day;
		Day.SetNum(PR);
		for (int32 x = 0; x < PR; ++x)
		{
			Day[x] = SolarElevation(Hours, -W * 0.5f + (x + 0.5f) * W / PR);
		}
		for (int32 y = 0; y < PR; ++y)
			for (int32 x = 0; x < PR; ++x)
			{
				const int32 i = y * PR + x;
				const float A = Data[i * 2] / 255.f;
				const uint8 Code = Data[i * 2 + 1];
				FLinearColor C;
				float Al;
				if (Product == EBlyskuchProduct::SatVis)
				{
					const float Lit = Smooth(-4.f, 12.f, Day[x]);
					const float Night = 0.88f * (1.f - Smooth(-6.f, 4.f, Day[x]));
					const float Ac = A * Lit;
					const float Thick = Code > 0 ? FMath::Clamp((40.f - (40.f - Code * 0.5f)) / 90.f, 0.f, 1.f) : 0.f;
					const float B = (0.62f + 0.38f * FMath::Min(1.f, A * 1.15f)) * (0.85f + 0.15f * Thick);
					Al = 1.f - (1.f - Night) * (1.f - Ac);
					const FLinearColor Warm = FMath::Lerp(FLinearColor(1.f, 0.82f, 0.62f), FLinearColor::White, Smooth(2.f, 20.f, Day[x]));
					C = Al > 1e-3f ? Warm * (B * Ac / Al) : FLinearColor::Black;
				}
				else
				{
					if (Code == 0)
					{
						// clear sky: the warm surface reads dark, warmer by day over land
						C = FLinearColor(0.06f, 0.06f, 0.06f);
						Al = 0.45f;
					}
					else
					{
						C = IRColor(40.f - Code * 0.5f);
						Al = 0.45f + 0.55f * A;
					}
				}
				Px[i] = FLinearColor(C.R, C.G, C.B, Al).ToFColor(false);
			}
	}
	else
	{
		return;
	}
	uint8* Copy = static_cast<uint8*>(FMemory::Malloc(Px.Num() * 4));
	FMemory::Memcpy(Copy, Px.GetData(), Px.Num() * 4);
	(Product == EBlyskuchProduct::Radar && RadarTex ? RadarTex.Get() : ProductTex.Get())->UpdateTextureRegions(0, 1, new FUpdateTextureRegion2D(0, 0, 0, 0, PR, PR), PR * 4, 4, Copy,
		[](uint8* D, const FUpdateTextureRegion2D* Rg) { FMemory::Free(D); delete Rg; });
	ProductShownHours = Hours;
}

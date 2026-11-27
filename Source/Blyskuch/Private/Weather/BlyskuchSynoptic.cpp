#include "Weather/BlyskuchSynoptic.h"

namespace
{
	float Smooth(float E0, float E1, float X)
	{
		const float T = FMath::Clamp((X - E0) / (E1 - E0), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}
	float Sig(float X) { return 1.f / (1.f + FMath::Exp(-FMath::Clamp(X, -30.f, 30.f))); }
	float Sq(float X) { return X * X; }
	float Wrap180(float A)
	{
		A = FMath::Fmod(A + 180.f, 360.f);
		if (A < 0.f) A += 360.f;
		return A - 180.f;
	}
	float Wrap360(float A)
	{
		A = FMath::Fmod(A, 360.f);
		return A < 0.f ? A + 360.f : A;
	}
	/** signed distance (km) of a point at polar angle Theta, radius R from a ray at angle A: r sin(d), saturating at +-r */
	float SignedDist(float R, float D)
	{
		return FMath::Abs(D) < 90.f ? R * FMath::Sin(FMath::DegreesToRadians(D)) : (D > 0.f ? R : -R);
	}
	float SegDist(const FVector2D& P, const FVector2D& A, const FVector2D& B)
	{
		const FVector2D AB = B - A;
		const double L2 = AB.SizeSquared();
		const double T = L2 > 1e-6 ? FMath::Clamp(FVector2D::DotProduct(P - A, AB) / L2, 0.0, 1.0) : 0.0;
		return float(FVector2D::Distance(P, A + AB * T));
	}
	uint32 HashI(int32 X, int32 Y, int32 Z)
	{
		uint32 H = uint32(X) * 374761393u + uint32(Y) * 668265263u + uint32(Z) * 2246822519u;
		H = (H ^ (H >> 13)) * 1274126177u;
		return H ^ (H >> 16);
	}
	float HashF(int32 X, int32 Y, int32 Z) { return float(HashI(X, Y, Z) & 0xFFFFFF) / float(0xFFFFFF); }

	/** air masses (see FBlyskuchAir) */
	struct FMass
	{
		float FreeT0, SurfNight, SurfAmp, SeaT, Td, SeaTd, Cap, ElevDep;
	};
	// subtropical high / trade winds: warm, subsiding air aloft, a stronger cap, drier: fair weather, an odd island shower
	constexpr FMass MBack = { 30.8f, 24.5f, 11.f, 26.f, 19.5f, 21.5f, 2.0f, 12.f };
	// warm sector: humid tropical air under a weaker cap (dew point and cap set per cyclone)
	constexpr FMass MWarm = { 30.5f, 24.5f, 12.f, 26.f, 21.f, 22.5f, 0.8f, 7.f };
	// behind the cold front: cool, dry, clear
	constexpr FMass MCold = { 25.f, 17.f, 10.f, 25.f, 9.f, 15.f, 1.5f, 15.f };
	// ahead of the warm front: cool, damp, stable, under the cloud shield
	constexpr FMass MCool = { 28.f, 21.5f, 9.f, 25.5f, 17.5f, 20.5f, 1.2f, 10.f };
	// tropical wave: very humid, cool aloft (unstable), hardly any cap
	constexpr FMass MTrop = { 29.6f, 24.5f, 10.f, 27.f, 22.5f, 24.f, 0.3f, 5.f };

	FMass Mix(const FMass& A, const FMass& B, float T)
	{
		return { FMath::Lerp(A.FreeT0, B.FreeT0, T), FMath::Lerp(A.SurfNight, B.SurfNight, T), FMath::Lerp(A.SurfAmp, B.SurfAmp, T),
			FMath::Lerp(A.SeaT, B.SeaT, T), FMath::Lerp(A.Td, B.Td, T), FMath::Lerp(A.SeaTd, B.SeaTd, T),
			FMath::Lerp(A.Cap, B.Cap, T), FMath::Lerp(A.ElevDep, B.ElevDep, T) };
	}
	void AddScaled(FMass& Acc, const FMass& M, float W)
	{
		Acc.FreeT0 += (M.FreeT0 - MBack.FreeT0) * W;
		Acc.SurfNight += (M.SurfNight - MBack.SurfNight) * W;
		Acc.SurfAmp += (M.SurfAmp - MBack.SurfAmp) * W;
		Acc.SeaT += (M.SeaT - MBack.SeaT) * W;
		Acc.Td += (M.Td - MBack.Td) * W;
		Acc.SeaTd += (M.SeaTd - MBack.SeaTd) * W;
		Acc.Cap += (M.Cap - MBack.Cap) * W;
		Acc.ElevDep += (M.ElevDep - MBack.ElevDep) * W;
	}

	/** rotate counter-clockwise as seen on the map (x east, y south) */
	FVector2D RotCCW(const FVector2D& V, float Deg)
	{
		const float A = FMath::DegreesToRadians(Deg);
		const float C = FMath::Cos(A), S = FMath::Sin(A);
		return FVector2D(V.X * C + V.Y * S, -V.X * S + V.Y * C);
	}
	FVector2D ClampLen(const FVector2D& V, float M)
	{
		const double L = V.Size();
		return L > M ? V * (M / L) : V;
	}
	constexpr float DomainKm = 5200.f;
}

// ============================================================================================ cyclone geometry
float FBlyskuchCyclone::Maturity() const
{
	return FMath::Clamp(Depth / (Kind == EBlyskuchSystem::Tropical ? 4.f : 6.f), 0.f, 1.f);
}

FVector2D FBlyskuchCyclone::Ray(float AngDeg) const
{
	const float A = FMath::DegreesToRadians(AngDeg);
	return Dir * FMath::Cos(A) + Right() * FMath::Sin(A);
}

float FBlyskuchCyclone::WarmAngle(float R) const
{
	return AngW + 12.f * Occlusion + BendW * R / 1000.f;
}

float FBlyskuchCyclone::ColdAngle(float R) const
{
	return AngC - 30.f * Occlusion + BendC * R / 1000.f;
}

FVector2D FBlyskuchCyclone::Triple() const
{
	// the occluded front grows from the low towards the apex of the warm sector
	return Pos + Ray(0.5f * (AngW + AngC) - 12.f) * (620.f * Occlusion);
}

void FBlyskuchCyclone::FrontLine(int32 Type, TArray<FVector2D>& Out) const
{
	Out.Reset();
	if (Kind != EBlyskuchSystem::Frontal)
	{
		return;
	}
	const FVector2D T = Triple();
	if (Type == 2)
	{
		if (Occlusion > 0.02f)
		{
			// slight cyclonic hook
			for (int32 k = 0; k <= 8; ++k)
			{
				const float U = k / 8.f;
				const FVector2D P = FMath::Lerp(Pos, T, U) + Right() * (-60.f * FMath::Sin(U * PI) * Occlusion);
				Out.Add(P);
			}
		}
		return;
	}
	const float Len = Type == 0 ? LenC : LenW;
	for (float R = 0.f; R <= Len + 1.f; R += 40.f)
	{
		Out.Add(T + Ray(Type == 0 ? ColdAngle(R) : WarmAngle(R)) * R);
	}
}

// ============================================================================================ noise
float FBlyskuchSynoptic::Noise3(float X, float Y, float Z)
{
	const int32 X0 = FMath::FloorToInt(X), Y0 = FMath::FloorToInt(Y), Z0 = FMath::FloorToInt(Z);
	float U = X - X0, V = Y - Y0, W = Z - Z0;
	U = U * U * (3.f - 2.f * U);
	V = V * V * (3.f - 2.f * V);
	W = W * W * (3.f - 2.f * W);
	auto L = [](float A, float B, float T) { return A + (B - A) * T; };
	const float A = L(L(HashF(X0, Y0, Z0), HashF(X0 + 1, Y0, Z0), U), L(HashF(X0, Y0 + 1, Z0), HashF(X0 + 1, Y0 + 1, Z0), U), V);
	const float B = L(L(HashF(X0, Y0, Z0 + 1), HashF(X0 + 1, Y0, Z0 + 1), U), L(HashF(X0, Y0 + 1, Z0 + 1), HashF(X0 + 1, Y0 + 1, Z0 + 1), U), V);
	return L(A, B, W);
}

float FBlyskuchSynoptic::Fbm(float X, float Y, float Z, int32 Oct)
{
	float S = 0.f, A = 0.5f, N = 0.f;
	for (int32 k = 0; k < Oct; ++k)
	{
		S += A * Noise3(X, Y, Z);
		N += A;
		X = X * 2.03f + 17.1f;
		Y = Y * 2.03f + 5.3f;
		Z = Z * 1.7f + 3.7f;
		A *= 0.5f;
	}
	return S / N;
}

// ============================================================================================ life cycle
void FBlyskuchSynoptic::Init(int32 Seed, double StartH)
{
	Rng.Initialize(Seed);
	Cyclones.Reset();
	Highs.Reset();
	// the semi-permanent subtropical high north-east of the island: east-south-east trade winds between systems
	FBlyskuchHigh Sub;
	Sub.Pos = FVector2D(1000.0, -1300.0);
	Sub.Strength = 22.f;
	Sub.Radius = 1500.f;
	Sub.bFixed = true;
	Highs.Add(Sub);
	// start in the middle of a season: simulate a week of systems before the game starts
	Time = StartH - 170.0;
	NextSpawn = Time + Rng.FRandRange(0.f, 40.f);
	StepTo(StartH);
}

void FBlyskuchSynoptic::Spawn(double At)
{
	FBlyskuchCyclone C;
	C.Id = NextId++;
	C.Seed = Rng.FRandRange(0.f, 100.f);
	float Heading;   // deg clockwise from east on the map
	float Offset;    // signed distance of the island to the right of the track, km
	float HoursToClosest;
	const float U = Rng.FRand();
	if (U < 0.13f)
	{
		// easterly wave / tropical depression drifting west-north-west
		C.Kind = EBlyskuchSystem::Tropical;
		Heading = Rng.FRandRange(180.f, 215.f);
		C.Speed = Rng.FRandRange(5.f, 8.f);
		C.Life = Rng.FRandRange(90.f, 140.f);
		C.MaxDepth = Rng.FRandRange(4.f, 10.f);
		C.Radius = Rng.FRandRange(220.f, 320.f);
		C.Moisture = Rng.FRandRange(0.8f, 1.f);
		C.CapK = 0.3f;
		Offset = Rng.FRandRange(-320.f, 320.f);
		HoursToClosest = Rng.FRandRange(40.f, 70.f);
	}
	else
	{
		const float V = Rng.FRand();
		// mostly from the west and south-west, also from the north-west (behind a trough), from the south and,
		// rarely, a cut-off low retrograding from the east
		Heading = V < 0.34f ? Rng.FRandRange(-15.f, 15.f)          // from W
			: V < 0.62f ? Rng.FRandRange(300.f, 330.f)               // from SW
			: V < 0.82f ? Rng.FRandRange(18.f, 45.f)                 // from NW
			: V < 0.93f ? Rng.FRandRange(265.f, 290.f)               // from S
			: Rng.FRandRange(165.f, 200.f);                          // from E
		C.Speed = Rng.FRandRange(8.f, 15.f);
		C.Life = Rng.FRandRange(100.f, 150.f);
		C.MaxDepth = Rng.FRandRange(7.f, 24.f);
		C.Radius = Rng.FRandRange(520.f, 720.f);
		C.Moisture = FMath::Clamp(Rng.FRandRange(0.15f, 1.05f), 0.f, 1.f);
		C.CapK = Rng.FRandRange(0.4f, 2.1f);
		C.Jet = Rng.FRandRange(0.7f, 1.3f);
		C.AngW = Rng.FRandRange(64.f, 80.f);
		C.AngC = Rng.FRandRange(152.f, 168.f);
		C.BendW = Rng.FRandRange(12.f, 26.f);
		C.BendC = Rng.FRandRange(14.f, 30.f);
		C.LenW = Rng.FRandRange(700.f, 1100.f);
		C.LenC = Rng.FRandRange(1200.f, 1900.f);
		// the island mostly ends up on the warm-sector (right) side of the track, sometimes the low passes right over it
		// or on the other side (only the warm-front cloud shield and the back of the low)
		Offset = Rng.FRandRange(-450.f, 1100.f);
		HoursToClosest = Rng.FRandRange(36.f, 64.f);
	}
	const float H = FMath::DegreesToRadians(Heading);
	C.Dir = FVector2D(FMath::Cos(H), FMath::Sin(H));
	C.Pos = -C.Right() * Offset - C.Dir * (C.Speed * 3.6f * HoursToClosest);
	C.Age = 0.f;
	Cyclones.Add(C);
	if (C.Kind == EBlyskuchSystem::Frontal)
	{
		// a migratory high builds in behind the cold front
		FBlyskuchHigh Hi;
		Hi.Pos = C.Pos - C.Dir * 1350.f - C.Right() * 250.f;
		Hi.Vel = C.VelocityKmh() * 0.9f;
		Hi.Strength = Rng.FRandRange(4.f, 10.f);
		Hi.Radius = Rng.FRandRange(800.f, 1100.f);
		Hi.Life = C.Life + 24.f;
		Highs.Add(Hi);
	}
}

void FBlyskuchSynoptic::StepTo(double H)
{
	while (Time < H)
	{
		const double Dt = FMath::Min(1.0, H - Time);
		if (Time + Dt >= NextSpawn)
		{
			Spawn(NextSpawn);
			// systems every ~2-3 days on average, sometimes back to back, sometimes a long fair spell
			NextSpawn += FMath::Clamp(-54.0 * FMath::Loge(FMath::Max(1e-3, double(Rng.FRand()))), 20.0, 120.0);
		}
		for (int32 c = Cyclones.Num() - 1; c >= 0; --c)
		{
			FBlyskuchCyclone& C = Cyclones[c];
			C.Age += float(Dt);
			C.Pos += C.VelocityKmh() * Dt;
			const float A = C.Age / C.Life;
			C.Depth = C.MaxDepth * Smooth(0.f, 0.38f, A) * (1.f - Smooth(0.62f, 1.f, A));
			C.Occlusion = C.Kind == EBlyskuchSystem::Frontal ? Smooth(0.35f, 0.85f, A) : 0.f;
			if (C.Age >= C.Life || FMath::Abs(C.Pos.X) > DomainKm || FMath::Abs(C.Pos.Y) > DomainKm)
			{
				Cyclones.RemoveAt(c);
			}
		}
		for (int32 k = Highs.Num() - 1; k >= 0; --k)
		{
			FBlyskuchHigh& Hi = Highs[k];
			if (Hi.bFixed)
			{
				continue;
			}
			Hi.Age += float(Dt);
			Hi.Pos += Hi.Vel * Dt;
			if (Hi.Age >= Hi.Life || FMath::Abs(Hi.Pos.X) > DomainKm || FMath::Abs(Hi.Pos.Y) > DomainKm)
			{
				Highs.RemoveAt(k);
			}
		}
		Time += Dt;
	}
}

void FBlyskuchSynoptic::Advance(double H)
{
	StepTo(H);
}

bool FBlyskuchSynoptic::SetupScenario(const FString& Name)
{
	Cyclones.Reset();
	Highs.RemoveAll([](const FBlyskuchHigh& Hi) { return !Hi.bFixed; });
	NextSpawn = Time + 60.0;
	if (Name == TEXT("fair"))
	{
		return true;
	}
	if (Name == TEXT("high"))
	{
		FBlyskuchHigh Hi;
		Hi.Pos = FVector2D(-150.0, 80.0);
		Hi.Vel = FVector2D(20.0, 0.0);
		Hi.Strength = 8.f;
		Hi.Radius = 950.f;
		Hi.Age = 40.f;
		Hi.Life = 140.f;
		Highs.Add(Hi);
		return true;
	}
	FBlyskuchCyclone C;
	C.Id = NextId++;
	C.Seed = 13.f;
	if (Name == TEXT("tropical"))
	{
		C.Kind = EBlyskuchSystem::Tropical;
		const float H = FMath::DegreesToRadians(195.f);
		C.Dir = FVector2D(FMath::Cos(H), FMath::Sin(H));
		C.Speed = 6.f;
		C.Life = 120.f;
		C.Age = 55.f;
		C.MaxDepth = 8.f;
		C.Radius = 280.f;
		C.Moisture = 0.95f;
		C.CapK = 0.3f;
		C.Depth = C.MaxDepth;
		C.Pos = FVector2D(90.0, 30.0);
		Cyclones.Add(C);
		return true;
	}
	// frontal: heading north-east, mature
	const float H = FMath::DegreesToRadians(318.f);
	C.Dir = FVector2D(FMath::Cos(H), FMath::Sin(H));
	C.Speed = 12.f;
	C.Life = 130.f;
	C.MaxDepth = 18.f;
	C.Moisture = 0.8f;
	C.CapK = 0.7f;
	C.Jet = 1.15f;
	C.Radius = 650.f;
	float Rel;   // wanted signed distance to the front, km
	int32 Front; // 0 cold 1 warm 2 occluded
	if (Name == TEXT("warmsector")) { C.Age = 50.f; Front = 0; Rel = 260.f; }
	else if (Name == TEXT("coldfront")) { C.Age = 52.f; Front = 0; Rel = 45.f; }
	else if (Name == TEXT("postfrontal")) { C.Age = 58.f; Front = 0; Rel = -180.f; }
	else if (Name == TEXT("warmfront")) { C.Age = 44.f; Front = 1; Rel = -140.f; }
	else if (Name == TEXT("cirrus")) { C.Age = 40.f; Front = 1; Rel = -650.f; }
	else if (Name == TEXT("occluded")) { C.Age = 95.f; Front = 2; Rel = 0.f; }
	else
	{
		return false;
	}
	const float A = C.Age / C.Life;
	C.Depth = C.MaxDepth * Smooth(0.f, 0.38f, A) * (1.f - Smooth(0.62f, 1.f, A));
	C.Occlusion = Smooth(0.35f, 0.85f, A);
	C.Pos = FVector2D::ZeroVector;
	const FVector2D TOff = C.Triple() - C.Pos;
	FVector2D RelP;
	if (Front == 2)
	{
		RelP = -TOff * 0.5f;   // halfway along the occluded front, relative to the triple point
	}
	else
	{
		const float R = 450.f;
		const float Ang = Front == 0 ? C.ColdAngle(R) - FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(Rel / R, -0.95f, 0.95f)))
			: C.WarmAngle(R) + FMath::RadiansToDegrees(FMath::Asin(FMath::Clamp(Rel / R, -0.95f, 0.95f)));
		RelP = C.Ray(Ang) * R;
	}
	// place the low so that the island (0,0) is at RelP from the triple point
	C.Pos = -TOff - RelP;
	Cyclones.Add(C);
	FBlyskuchHigh Hi;
	Hi.Pos = C.Pos - C.Dir * 1350.f - C.Right() * 250.f;
	Hi.Vel = C.VelocityKmh() * 0.9f;
	Hi.Strength = 7.f;
	Hi.Radius = 950.f;
	Hi.Age = C.Age;
	Hi.Life = C.Life + 24.f;
	Highs.Add(Hi);
	return true;
}

// ============================================================================================ fields
float FBlyskuchSynoptic::Pressure(const FVector2D& P) const
{
	float Pr = 1013.f;
	for (const FBlyskuchHigh& Hi : Highs)
	{
		const float Env = Hi.bFixed ? 1.f : Smooth(0.f, 0.15f, Hi.Age / Hi.Life) * (1.f - Smooth(0.75f, 1.f, Hi.Age / Hi.Life));
		Pr += Hi.Strength * Env * FMath::Exp(-float(FVector2D::DistSquared(P, Hi.Pos)) / Sq(Hi.Radius));
	}
	for (const FBlyskuchCyclone& C : Cyclones)
	{
		Pr -= C.Depth * FMath::Exp(-float(FVector2D::DistSquared(P, C.Pos)) / Sq(C.Radius));
	}
	return Pr;
}

FVector2D FBlyskuchSynoptic::Geostrophic(const FVector2D& P) const
{
	constexpr float E = 25.f;
	const float Dx = (Pressure(P + FVector2D(E, 0)) - Pressure(P - FVector2D(E, 0))) / (2.f * E);   // hPa/km
	const float Dy = (Pressure(P + FVector2D(0, E)) - Pressure(P - FVector2D(0, E))) / (2.f * E);
	// V = k x grad p / (rho f) with y pointing south; 0.1 Pa/m per hPa/km, rho 1.2, f 1e-4
	return ClampLen(FVector2D(Dy, -Dx) * 833.f, 30.f);
}

void FBlyskuchSynoptic::Winds(const FVector2D& P, FVector2D& W0, FVector2D& W3, FVector2D& W6, FVector2D& W10) const
{
	const FVector2D Vg = Geostrophic(P);
	// steering flow aloft: systems move with the mid-level wind, the jet is about twice as fast as the lows
	FVector2D S = FVector2D::ZeroVector;
	for (const FBlyskuchCyclone& C : Cyclones)
	{
		const float W = FMath::Exp(-float(FVector2D::DistSquared(P, C.Pos)) / Sq(1700.f)) * C.Maturity();
		S += C.Dir * (C.Speed * (C.Kind == EBlyskuchSystem::Frontal ? 1.7f * C.Jet : 1.f)) * W;
	}
	// surface: friction slows the wind and turns it ~22 deg towards low pressure
	W0 = ClampLen(RotCCW(Vg, 22.f) * 0.72f, 16.f);
	W3 = ClampLen(Vg * 0.95f + S * 0.35f + FVector2D(2.0, 0.0), 26.f);
	W6 = ClampLen(Vg * 0.55f + S * 0.95f + FVector2D(5.0, 0.0), 38.f);
	W10 = ClampLen(Vg * 0.3f + S * 1.45f + FVector2D(11.0, 0.0), 55.f);
}

FBlyskuchAir FBlyskuchSynoptic::Air(const FVector2D& P) const
{
	FBlyskuchAir Out;
	FMass Acc = MBack;
	float WSum = 0.f;
	float Low = 0.f, LowB = 0.f, LowT = 0.f, LowW = 0.f;
	float Hi = 0.f, HiB = 0.f, HiT = 0.f, HiW = 0.f;
	float Rain = 0.f, Lift = 0.f, ConvDay = 0.f, ConvForced = 0.f;
	float BestI = 0.f;
	EBlyskuchSector BestSector = EBlyskuchSector::Background;

	auto AddLow = [&](float Cov, float Base, float Top)
	{
		if (Cov <= 1e-3f) return;
		Low = 1.f - (1.f - Low) * (1.f - FMath::Clamp(Cov, 0.f, 1.f));
		LowB += Base * Cov; LowT += Top * Cov; LowW += Cov;
	};
	auto AddHi = [&](float Cov, float Base, float Top)
	{
		if (Cov <= 1e-3f) return;
		Hi = 1.f - (1.f - Hi) * (1.f - FMath::Clamp(Cov, 0.f, 1.f));
		HiB += Base * Cov; HiT += Top * Cov; HiW += Cov;
	};

	for (const FBlyskuchCyclone& C : Cyclones)
	{
		const FVector2D DL = P - C.Pos;
		const float DistL = float(DL.Size());
		const float M = C.Maturity();
		if (M <= 0.01f)
		{
			continue;
		}
		if (C.Kind == EBlyskuchSystem::Tropical)
		{
			const float W = FMath::Exp(-Sq(DistL / (1.6f * C.Radius))) * M;
			if (W < 0.003f) continue;
			const float Th = FMath::Atan2(float(DL.Y), float(DL.X));
			const float Ph = DistL / 140.f - Th / PI + C.Age * 0.08f;          // two spiral arms curling in
			const float Band = FMath::Pow(0.5f + 0.5f * FMath::Cos(2.f * PI * Ph), 3.f);
			const float Inner = FMath::Exp(-Sq(DistL / (0.45f * C.Radius)));
			AddScaled(Acc, MTrop, W);
			WSum += W;
			Lift += W * (1.8f * Band + 1.1f * Inner);
			AddHi(W * 0.85f, 10000.f, 14000.f);
			AddLow(W * (0.55f * Band + 0.75f * Inner), 600.f, 5000.f);
			Rain += W * (4.f * Band + 6.f * Inner);
			ConvForced = FMath::Max(ConvForced, W * (0.55f * Band + 0.5f * Inner + 0.2f));
			ConvDay = FMath::Max(ConvDay, W * 0.3f);
			if (W > BestI) { BestI = W; BestSector = EBlyskuchSector::Tropical; }
			continue;
		}

		const float I = FMath::Exp(-Sq(DistL / (2.3f * C.Radius))) * Smooth(0.f, 0.5f, M);
		if (I < 0.003f) continue;
		const FVector2D T = C.Triple();
		const FVector2D D = P - T;
		const float R = float(D.Size());
		const float Th = Wrap360(FMath::RadiansToDegrees(FMath::Atan2(float(FVector2D::DotProduct(D, C.Right())), float(FVector2D::DotProduct(D, C.Dir)))));
		const float AW = C.WarmAngle(R), AC = C.ColdAngle(R);
		const float DW = Wrap180(Th - AW);
		const float DC = Wrap180(AC - Th);
		const float SW = SignedDist(R, DW);   // + into the warm sector, - ahead of the warm front
		const float SC = SignedDist(R, DC);   // + ahead of the cold front (warm side), - behind it
		const float WS = Sig(SW / 22.f) * Sig(SC / 5.f);
		const float Span = 360.f - (AC - AW);
		const float Phi = Wrap360(Th - AC);
		const float ColdShare = 1.f - Smooth(0.3f * Span, 0.7f * Span, Phi);   // behind the cold front .. ahead of the warm front
		const float WCold = (1.f - WS) * ColdShare;
		const float WCool = (1.f - WS) * (1.f - ColdShare);
		const float Core = M * FMath::Exp(-Sq(DistL / (330.f + 280.f * C.Occlusion)));

		FMass Warm = MWarm;
		Warm.Td = 18.8f + 4.4f * C.Moisture;
		Warm.SeaTd = 20.5f + 2.5f * C.Moisture;
		Warm.Cap = C.CapK;
		Warm.ElevDep = FMath::Lerp(11.f, 6.f, C.Moisture);
		FMass Here = Mix(Mix(Mix(MCold, MCool, WCool / FMath::Max(WCold + WCool, 1e-4f)), Warm, WS), MCool, Core * 0.7f);
		AddScaled(Acc, Here, I);
		WSum += I;

		const float FC = 1.f - Smooth(0.7f * C.LenC, C.LenC, R);
		const float FW = 1.f - Smooth(0.7f * C.LenW, C.LenW, R);
		// forced ascent: the cold front (narrow, strong: squall lines), a pre-frontal trough, the warm front, the occlusion
		const float OccD = SegDist(P, C.Pos, T);
		const float OccB = M * C.Occlusion * FMath::Exp(-Sq(OccD / 110.f));
		const float LiftC = M * FC * (3.4f * FMath::Exp(-Sq((SC - 5.f) / 8.f)) + 0.7f * FMath::Exp(-Sq((SC - 75.f) / 35.f))) * Sig(SW / 22.f);
		const float LiftW = M * FW * 0.9f * FMath::Exp(-Sq((SW + 25.f) / 35.f));
		Lift += LiftC + LiftW + 0.6f * Core + 0.9f * OccB;

		// cloud shield ahead of the warm front: rising warm air over the wedge of cool air (slope ~1:150)
		const float NB = Fbm(float(DL.X) / 230.f + C.Seed, float(DL.Y) / 230.f, C.Age / 20.f, 3);            // large patches
		const float NR = Fbm(float(DL.X) / 48.f + C.Seed * 3.f, float(DL.Y) / 48.f, C.Age / 5.f, 3);           // rain bands
		const float Tex = FMath::Lerp(0.6f, 1.25f, NB);
		const float RainTex = 1.9f * Smooth(0.3f, 0.8f, NR);   // bands with dry gaps between them
		if (SW < 20.f && DW > -125.f)
		{
			const float X = -SW;   // km ahead of the surface warm front
			const float Sh = M * FW * Smooth(-125.f, -95.f, DW);
			const float Ns = Sh * Smooth(-15.f, 15.f, X) * (1.f - Smooth(190.f, 330.f, X)) * Tex;
			AddLow(Ns, FMath::Clamp(500.f + 4.f * X, 500.f, 2200.f), FMath::Clamp(6000.f - 5.f * X, 3200.f, 6000.f));
			Rain += Ns * (1.f + 4.f * (1.f - Smooth(0.f, 280.f, X))) * RainTex;
			const float Hs = Sh * Smooth(-30.f, 0.f, X) * (1.f - Smooth(350.f, 1150.f, X)) * Tex;
			const float HBase = FMath::Clamp(2200.f + 7.5f * X, 2200.f, 9500.f);
			AddHi(Hs, HBase, FMath::Min(HBase + FMath::Max(1500.f, 5000.f - 4.f * X), 12500.f));
		}
		// behind the cold front: a narrow band of rain and mid cloud, then clearing
		if (SC < 0.f && DC > -125.f)
		{
			const float Y = -SC;
			const float Cf = M * FC * Smooth(-125.f, -95.f, DC);
			AddLow(Cf * 0.75f * FMath::Exp(-Sq(Y / 60.f)) * Tex, 900.f, 4000.f);
			Rain += Cf * 2.f * FMath::Exp(-Sq(Y / 35.f)) * RainTex;
			AddHi(Cf * 0.8f * FMath::Exp(-Sq((Y - 40.f) / 110.f)) * Tex, 5500.f, 10500.f);
		}
		// the low centre (comma head) and the occluded front
		AddLow(FMath::Max(Core * 0.95f, OccB * 0.9f) * Tex, 700.f, 6500.f);
		AddHi(Core * Tex, 4500.f, 10500.f);
		const float CoreRain = M * FMath::Exp(-Sq(DistL / (190.f + 190.f * C.Occlusion)));   // rain only near the centre
		Rain += (3.5f * CoreRain + 3.f * OccB) * RainTex;

		// convection: the sun-driven warm sector (weakened by a strong cap, dry air) and lines forced by the cold front
		const float CapF = 1.f - Smooth(0.9f, 2.2f, C.CapK);
		ConvDay = FMath::Max(ConvDay, WS * I * M * (0.25f + 0.75f * C.Moisture) * CapF);
		ConvForced = FMath::Max(ConvForced, FMath::Clamp(LiftC / 2.6f, 0.f, 1.f) * (0.35f + 0.65f * C.Moisture) * WS * 1.4f);

		if (I > BestI)
		{
			BestI = I;
			BestSector = Core > 0.5f || OccB > 0.5f ? EBlyskuchSector::Core
				: WS > 0.5f ? EBlyskuchSector::WarmSector : WCold > WCool ? EBlyskuchSector::ColdAir : EBlyskuchSector::CoolAir;
		}
	}
	if (WSum > 1.f)
	{
		// overlapping systems: average instead of adding up
		const float K = 1.f / WSum;
		Acc.FreeT0 = MBack.FreeT0 + (Acc.FreeT0 - MBack.FreeT0) * K;
		Acc.SurfNight = MBack.SurfNight + (Acc.SurfNight - MBack.SurfNight) * K;
		Acc.SurfAmp = MBack.SurfAmp + (Acc.SurfAmp - MBack.SurfAmp) * K;
		Acc.SeaT = MBack.SeaT + (Acc.SeaT - MBack.SeaT) * K;
		Acc.Td = MBack.Td + (Acc.Td - MBack.Td) * K;
		Acc.SeaTd = MBack.SeaTd + (Acc.SeaTd - MBack.SeaTd) * K;
		Acc.Cap = MBack.Cap + (Acc.Cap - MBack.Cap) * K;
		Acc.ElevDep = MBack.ElevDep + (Acc.ElevDep - MBack.ElevDep) * K;
	}

	// migratory highs: subsidence warms and dries the air aloft, strengthens the cap and clears the sky
	float Subs = 0.f;
	for (const FBlyskuchHigh& H : Highs)
	{
		if (H.bFixed) continue;
		const float Env = Smooth(0.f, 0.15f, H.Age / H.Life) * (1.f - Smooth(0.75f, 1.f, H.Age / H.Life));
		Subs += H.Strength / 7.f * Env * FMath::Exp(-float(FVector2D::DistSquared(P, H.Pos)) / Sq(H.Radius));
	}
	Subs = FMath::Clamp(Subs, 0.f, 1.f);

	Out.FreeT0 = Acc.FreeT0 + 0.5f * Subs;
	Out.SurfNight = Acc.SurfNight - 1.5f * Subs;
	Out.SurfAmp = Acc.SurfAmp + 1.f * Subs;
	Out.SeaT = Acc.SeaT;
	Out.Td = Acc.Td - 3.f * Subs;
	Out.SeaTd = Acc.SeaTd - 1.5f * Subs;
	Out.Cap = Acc.Cap + 1.5f * Subs;
	Out.ElevDep = Acc.ElevDep + 4.f * Subs;
	Out.Lift = Lift * (1.f - 0.6f * Subs);
	Out.LowCov = FMath::Clamp(Low * (1.f - 0.7f * Subs), 0.f, 1.f);
	Out.LowBase = LowW > 0.f ? LowB / LowW : 800.f;
	Out.LowTop = LowW > 0.f ? LowT / LowW : 3000.f;
	Out.HiCov = FMath::Clamp(Hi * (1.f - 0.7f * Subs), 0.f, 1.f);
	Out.HiBase = HiW > 0.f ? HiB / HiW : 7000.f;
	Out.HiTop = HiW > 0.f ? HiT / HiW : 10000.f;
	Out.Rain = FMath::Clamp(Rain * (1.f - Subs), 0.f, 25.f);
	Out.Pressure = Pressure(P);
	Out.ConvDay = FMath::Clamp(ConvDay * (1.f - Subs), 0.f, 1.f);
	Out.ConvForced = FMath::Clamp(ConvForced * (1.f - Subs), 0.f, 1.f);
	Out.Subsidence = Subs;
	Out.Sector = BestI > 0.25f ? BestSector : (Subs > 0.3f ? EBlyskuchSector::High : EBlyskuchSector::Background);
	return Out;
}

float FBlyskuchSynoptic::GeoLand(const FVector2D& P) const
{
	const float D = float(P.Size());
	// the mainland lies some 400 km to the north-west; scattered islands elsewhere; open sea around the island
	const float NW = float(-P.X - P.Y) / 1.4142f;
	const float V = (NW - 420.f) / 500.f + (Fbm(float(P.X) / 650.f + 3.1f, float(P.Y) / 650.f + 7.7f, 0.5f, 5) - 0.5f) * 1.7f;
	float L = Smooth(-0.03f, 0.03f, V);
	const float Isl = Fbm(float(P.X) / 120.f + 11.f, float(P.Y) / 120.f + 5.f, 1.5f, 4) - 0.69f;
	L = FMath::Max(L, Smooth(0.f, 0.025f, Isl) * Smooth(150.f, 320.f, D));
	return L * Smooth(110.f, 220.f, D);
}

void FBlyskuchSynoptic::FrontDistances(const FBlyskuchCyclone& C, const FVector2D& P, float& OutSW, float& OutSC, float& OutR, bool& bOutBesideW, bool& bOutBesideC)
{
	const FVector2D D = P - C.Triple();
	const float R = float(D.Size());
	const float Th = Wrap360(FMath::RadiansToDegrees(FMath::Atan2(float(FVector2D::DotProduct(D, C.Right())), float(FVector2D::DotProduct(D, C.Dir)))));
	const float DW = Wrap180(Th - C.WarmAngle(R));
	const float DC = Wrap180(C.ColdAngle(R) - Th);
	OutSW = SignedDist(R, DW);
	OutSC = SignedDist(R, DC);
	OutR = R;
	bOutBesideW = FMath::Abs(DW) < 80.f && R < C.LenW;
	bOutBesideC = FMath::Abs(DC) < 80.f && R < C.LenC;
}

bool FBlyskuchSynoptic::NextFront(const FVector2D& P, int32& OutType, float& OutKm, float& OutHours) const
{
	bool bAny = false;
	OutHours = 48.f;
	for (const FBlyskuchCyclone& C : Cyclones)
	{
		if (C.Kind != EBlyskuchSystem::Frontal || C.Maturity() < 0.3f)
		{
			continue;
		}
		float SW0, SC0, R0, SW1, SC1, R1;
		bool BW0, BC0, BW1, BC1;
		FrontDistances(C, P, SW0, SC0, R0, BW0, BC0);
		FBlyskuchCyclone Later = C;
		Later.Pos += C.VelocityKmh();
		FrontDistances(Later, P, SW1, SC1, R1, BW1, BC1);
		// cold front still to come: we are ahead of it (warm side) and it closes in
		if (BC0 && SC0 > 0.f && SC1 < SC0)
		{
			const float Eta = SC0 / (SC0 - SC1);
			if (Eta < OutHours) { OutHours = Eta; OutKm = SC0; OutType = 0; bAny = true; }
		}
		// warm front still to come: we are in the cool air ahead of it
		if (BW0 && SW0 < 0.f && SW1 > SW0)
		{
			const float Eta = -SW0 / (SW1 - SW0);
			if (Eta < OutHours) { OutHours = Eta; OutKm = -SW0; OutType = 1; bAny = true; }
		}
	}
	return bAny;
}

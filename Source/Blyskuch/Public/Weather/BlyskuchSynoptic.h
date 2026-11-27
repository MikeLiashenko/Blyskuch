#pragma once

#include "CoreMinimal.h"
#include "Math/RandomStream.h"

/**
 * Large-scale weather around the 64 km world (see FBlyskuchSynoptic).
 * Coordinates are km with x east, y south (the game's axes), the world map centre at (0, 0); time is hours of game time.
 */

enum class EBlyskuchSystem : uint8
{
	Frontal,    // mid-latitude wave cyclone with warm, cold and occluded fronts
	Tropical,   // easterly wave / tropical depression: no fronts, spiral rain bands
};

/** Which air the point is in (for the HUD and the products). */
enum class EBlyskuchSector : uint8
{
	Background,  // subtropical high, trade winds
	High,        // migratory anticyclone behind a cold front
	WarmSector,  // between the warm and the cold front
	ColdAir,     // behind the cold front
	CoolAir,     // ahead of the warm front (under its cloud shield)
	Core,        // around the low centre / occlusion
	Tropical,
};

struct FBlyskuchCyclone
{
	int32 Id = 0;
	EBlyskuchSystem Kind = EBlyskuchSystem::Frontal;
	FVector2D Pos = FVector2D::ZeroVector;   // low centre, km
	FVector2D Dir = FVector2D(1.0, 0.0);     // unit direction of motion
	float Speed = 12.f;        // m/s
	float Age = 0.f;           // h
	float Life = 120.f;        // h
	float MaxDepth = 14.f;     // hPa below the surroundings at maturity
	float Depth = 0.f;
	float Radius = 650.f;      // km, e-folding radius of the pressure dip
	float Occlusion = 0.f;     // 0 open wave .. 1 fully occluded
	float Moisture = 0.6f;     // warm-sector moisture 0..1
	float CapK = 1.f;          // warm-sector capping inversion, K
	float Jet = 1.f;           // upper-level wind factor
	// front shape: angle clockwise from the motion at the triple point (deg), bend per 1000 km (deg), length (km)
	float AngW = 72.f, AngC = 160.f, BendW = 20.f, BendC = 22.f, LenW = 900.f, LenC = 1500.f;
	float Seed = 0.f;          // noise offset

	FVector2D Right() const { return FVector2D(-Dir.Y, Dir.X); }   // 90 deg clockwise seen from above
	FVector2D VelocityKmh() const { return Dir * (Speed * 3.6f); }
	float Maturity() const;
	/** unit vector at AngDeg clockwise from the motion */
	FVector2D Ray(float AngDeg) const;
	float WarmAngle(float R) const;
	float ColdAngle(float R) const;
	FVector2D Triple() const;
	/** surface front as a polyline (km): 0 cold, 1 warm, 2 occluded */
	void FrontLine(int32 Type, TArray<FVector2D>& Out) const;
};

struct FBlyskuchHigh
{
	FVector2D Pos = FVector2D::ZeroVector;
	FVector2D Vel = FVector2D::ZeroVector;   // km/h
	float Strength = 6.f;    // hPa
	float Radius = 900.f;    // km
	float Age = 0.f, Life = 1e9f;
	bool bFixed = false;     // the subtropical high that drives the trade winds
};

/** Air mass and synoptic forcing at a point. Temperatures in C, heights in m above sea level. */
struct FBlyskuchAir
{
	float FreeT0 = 30.5f;     // free atmosphere (7 K/km) extrapolated to sea level
	float SurfNight = 24.f;   // land air temperature at sea level without sun
	float SurfAmp = 12.f;     // daytime heating of the land air at full sun
	float SeaT = 25.5f;       // air over the sea
	float Td = 21.f;          // land dew point at sea level
	float SeaTd = 22.f;
	float Cap = 0.8f;         // capping inversion, K
	float ElevDep = 12.f;     // dew-point depression of the elevated (residual) layer, K
	float Lift = 0.f;         // forced ascent at fronts, m/s (breaks the cap)
	float LowCov = 0.f, LowBase = 800.f, LowTop = 3000.f;     // nimbostratus / stratus deck
	float HiCov = 0.f, HiBase = 7000.f, HiTop = 10000.f;      // altostratus / cirrostratus / cirrus
	float Rain = 0.f;         // stratiform rain, mm/h
	float Pressure = 1013.f;  // sea-level pressure, hPa
	float ConvDay = 0.f;      // convective potential driven by the sun (warm sector), 0..1
	float ConvForced = 0.f;   // convective potential forced by fronts / tropical bands, 0..1
	float Subsidence = 0.f;   // 0..1 under highs: suppresses cumulus
	EBlyskuchSector Sector = EBlyskuchSector::Background;
};

/**
 * Travelling weather systems on a 7000 km domain. Frontal cyclones come from varying directions (mostly west and south-west,
 * also north-west and south), deepen for ~2 days, occlude and fill; each is followed by a migratory high. Tropical waves
 * drift in from the east. A fixed subtropical high to the north-east gives the trade winds between systems.
 *
 * Fronts follow the Norwegian model in the frame of the cyclone: the warm front leaves the triple point ~70 deg right of the
 * motion, the cold front ~160 deg, both curving away; the warm sector between them is warm, moist and capped (the storm
 * days); behind the cold front cool dry air; ahead of the warm front an overrunning cloud shield (cirrus 1000 km ahead,
 * altostratus, nimbostratus and steady rain near the surface front). The occluded front joins the low and the triple point.
 */
class BLYSKUCH_API FBlyskuchSynoptic
{
public:
	/** start at absolute game time StartH with a climatological set of systems (simulated from StartH - spin-up) */
	void Init(int32 Seed, double StartH);
	/** move every system to absolute time H */
	void Advance(double H);
	/** debug / screenshots: replace the systems so the world is in a given situation now:
	 * warmsector, coldfront, warmfront, high, tropical, occluded */
	bool SetupScenario(const FString& Name);

	FBlyskuchAir Air(const FVector2D& P) const;
	float Pressure(const FVector2D& P) const;
	/** geostrophic wind, m/s (x east, y south) */
	FVector2D Geostrophic(const FVector2D& P) const;
	void Winds(const FVector2D& P, FVector2D& W0, FVector2D& W3, FVector2D& W6, FVector2D& W10) const;
	/** the next front to pass over P: 0 cold, 1 warm; distance (km) and hours until it arrives; false if none within 2 days */
	bool NextFront(const FVector2D& P, int32& OutType, float& OutKm, float& OutHours) const;
	/** signed distances (km) of P to a cyclone's warm front (+ inside the warm sector) and cold front (+ ahead of it) */
	static void FrontDistances(const FBlyskuchCyclone& C, const FVector2D& P, float& OutSW, float& OutSC, float& OutR, bool& bOutBesideW, bool& bOutBesideC);
	/** fictional geography outside the simulated map: land fraction 0..1 */
	float GeoLand(const FVector2D& P) const;

	const TArray<FBlyskuchCyclone>& GetCyclones() const { return Cyclones; }
	const TArray<FBlyskuchHigh>& GetHighs() const { return Highs; }
	double Now() const { return Time; }

	/** smooth 3D value noise 0..1 and its fBm */
	static float Noise3(float X, float Y, float Z);
	static float Fbm(float X, float Y, float Z, int32 Oct);

private:
	void Spawn(double At);
	void StepTo(double H);

	TArray<FBlyskuchCyclone> Cyclones;
	TArray<FBlyskuchHigh> Highs;
	FRandomStream Rng;
	double Time = 0.0;
	double NextSpawn = 0.0;
	int32 NextId = 1;
};

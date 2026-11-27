#include "City/BlyskuchInterior.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "UObject/StrongObjectPtr.h"

namespace BlyskuchInteriorLib
{
	struct FMats
	{
		bool bLoaded = false;
		TStrongObjectPtr<UStaticMesh> Cube;
		TStrongObjectPtr<UMaterialInterface> Plaster, Stucco, Beige, Terrazzo, Granite, Concrete, Metal, Lamp;

		static UMaterialInterface* L(const TCHAR* Name)
		{
			const FString P = FString::Printf(TEXT("/Game/World/Materials/%s.%s"), Name, Name);
			UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, *P);
			return M ? M : LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/MI_Concrete_Bridge.MI_Concrete_Bridge"));
		}

		void Load()
		{
			if (bLoaded) return;
			bLoaded = true;
			Cube.Reset(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube")));
			Plaster.Reset(L(TEXT("MI_Int_Plaster")));
			Stucco.Reset(L(TEXT("MI_Int_Stucco")));
			Beige.Reset(L(TEXT("MI_Int_Beige")));
			Terrazzo.Reset(L(TEXT("MI_Int_Terrazzo")));
			Granite.Reset(L(TEXT("MI_Int_Granite")));
			Concrete.Reset(L(TEXT("MI_Int_Concrete")));
			Metal.Reset(L(TEXT("MI_Int_Metal")));
			Lamp.Reset(L(TEXT("M_Int_Lamp")));
		}
	};

	FMats& Mats()
	{
		static FMats M;
		M.Load();
		return M;
	}

	// sizes (cm)
	constexpr float SlabT = 30.f;
	constexpr float WallT = 12.f;
	constexpr float CoreWallT = 20.f;
	constexpr float DoorW = 100.f;
	constexpr float DoorH = 215.f;
	constexpr float StepRun = 28.f;
	constexpr float FlightW = 140.f;
}

ABlyskuchInterior::ABlyskuchInterior()
{
	PrimaryActorTick.bCanEverTick = false;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Static);
	RootComponent = Root;
}

void ABlyskuchInterior::Box(const FVector& Min, const FVector& Max, UMaterialInterface* Mat)
{
	const FVector Size = Max - Min;
	if (Size.X < 1.f || Size.Y < 1.f || Size.Z < 1.f) return;
	Pending.FindOrAdd(Mat).Add(FTransform(FQuat::Identity, (Min + Max) * 0.5f, Size / 100.f));
}

void ABlyskuchInterior::Slab(const FBox2D& A, const FBox2D& H, float ZTop, float Thick, UMaterialInterface* Top)
{
	const float Z0 = ZTop - Thick;
	if (!H.bIsValid)
	{
		Box(FVector(A.Min.X, A.Min.Y, Z0), FVector(A.Max.X, A.Max.Y, ZTop), Top);
		return;
	}
	// four pieces around the hole
	Box(FVector(A.Min.X, A.Min.Y, Z0), FVector(H.Min.X, A.Max.Y, ZTop), Top);
	Box(FVector(H.Max.X, A.Min.Y, Z0), FVector(A.Max.X, A.Max.Y, ZTop), Top);
	Box(FVector(H.Min.X, A.Min.Y, Z0), FVector(H.Max.X, H.Min.Y, ZTop), Top);
	Box(FVector(H.Min.X, H.Max.Y, Z0), FVector(H.Max.X, A.Max.Y, ZTop), Top);
}

void ABlyskuchInterior::WallY(float X0, float X1, float Y0, float Y1, float Z0, float Z1, const TArray<float>& Doors, float DW, UMaterialInterface* Mat)
{
	float Y = Y0;
	TArray<float> D = Doors;
	D.Sort();
	for (float C : D)
	{
		const float A = C - DW * 0.5f, B = C + DW * 0.5f;
		if (A < Y || B > Y1) continue;
		Box(FVector(X0, Y, Z0), FVector(X1, A, Z1), Mat);
		Box(FVector(X0, A, Z0 + BlyskuchInteriorLib::DoorH), FVector(X1, B, Z1), Mat); // lintel
		Y = B;
	}
	Box(FVector(X0, Y, Z0), FVector(X1, Y1, Z1), Mat);
}

void ABlyskuchInterior::WallX(float Y0, float Y1, float X0, float X1, float Z0, float Z1, const TArray<float>& Doors, float DW, UMaterialInterface* Mat)
{
	float X = X0;
	TArray<float> D = Doors;
	D.Sort();
	for (float C : D)
	{
		const float A = C - DW * 0.5f, B = C + DW * 0.5f;
		if (A < X || B > X1) continue;
		Box(FVector(X, Y0, Z0), FVector(A, Y1, Z1), Mat);
		Box(FVector(A, Y0, Z0 + BlyskuchInteriorLib::DoorH), FVector(B, Y1, Z1), Mat);
		X = B;
	}
	Box(FVector(X, Y0, Z0), FVector(X1, Y1, Z1), Mat);
}

void ABlyskuchInterior::Flush()
{
	BlyskuchInteriorLib::FMats& M = BlyskuchInteriorLib::Mats();
	for (TPair<UMaterialInterface*, TArray<FTransform>>& KV : Pending)
	{
		TObjectPtr<UInstancedStaticMeshComponent>* Found = Pools.Find(KV.Key);
		UInstancedStaticMeshComponent* C = Found ? Found->Get() : nullptr;
		if (!C)
		{
			C = NewObject<UInstancedStaticMeshComponent>(this);
			C->SetStaticMesh(M.Cube.Get());
			C->SetMaterial(0, KV.Key);
			C->SetMobility(EComponentMobility::Static);
			C->SetupAttachment(Root);
			C->RegisterComponent();
			AddInstanceComponent(C);
			Pools.Add(KV.Key, C);
		}
		for (FTransform& T : KV.Value) T = T * BuildingToActor;
		C->AddInstances(KV.Value, false, false, false);
	}
	Pending.Reset();
}

void ABlyskuchInterior::Build(const FBlyskuchBuildingSpec& Spec)
{
	using namespace BlyskuchInteriorLib;
	FMats& M = Mats();
	if (!M.Cube.IsValid()) return;
	// building frame -> actor frame (the actor may have been spawned anywhere; its root is static)
	BuildingToActor = FTransform(FRotator(0.f, Spec.Yaw, 0.f), Spec.Center).GetRelativeTransform(GetActorTransform());
	FRandomStream Rng(Spec.Seed ^ 0x5bd1e995);

	// ---- storeys from the facade bands (tall bands hold two storeys, thin crown bands are parapets)
	TArray<float> Bands;
	int32 TopBands = 0;
	ABlyskuchBuildingCluster::ResolveBands(Spec, Bands, TopBands);
	TArray<FVector2D> Storeys; // (bottom, top) cm above ground
	float Z = 0.f;
	for (int32 i = 0; i < Bands.Num(); ++i)
	{
		const float H = Bands[i];
		const bool bCrown = i >= Bands.Num() - TopBands && H < 260.f;
		if (!bCrown && H >= 240.f)
		{
			if (H > 650.f)
			{
				Storeys.Add(FVector2D(Z, Z + H * 0.5f));
				Storeys.Add(FVector2D(Z + H * 0.5f, Z + H));
			}
			else
			{
				Storeys.Add(FVector2D(Z, Z + H));
			}
		}
		Z += H;
	}
	if (Storeys.Num() == 0) return;
	Floors = Storeys.Num();
	{
		FString Zs;
		for (const FVector2D& S : Storeys) Zs += FString::Printf(TEXT(" %.0f"), S.X);
		UE_LOG(LogTemp, Verbose, TEXT("interior %s: storeys at%s"), *Spec.Kind, *Zs);
		if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchShots"))) UE_LOG(LogTemp, Display, TEXT("interior %s %.0f,%.0f: storeys at%s"), *Spec.Style, Spec.Center.X, Spec.Center.Y, *Zs);
	}

	// ---- facade pieces in building space: they set how deep the interior can reach
	const FTransform BuildingXf(FRotator(0.f, Spec.Yaw, 0.f), Spec.Center);
	TArray<FBlyskuchPlacedPiece> Pieces;
	float Depth = 30.f;
	ABlyskuchBuildingCluster::ForEachPiece(Spec, [&](const FBlyskuchPlacedPiece& P)
	{
		FBlyskuchPlacedPiece L = P;
		L.Xf = P.Xf.GetRelativeTransform(BuildingXf);
		Pieces.Add(L);
		if (!P.bCorner) Depth = FMath::Max(Depth, float(-P.Box.Min.X));
	});
	const float LiningT = 8.f;
	const float In = FMath::Min(Depth, 700.f) + LiningT + 4.f;
	const float HX = Spec.Depth * 0.5f, HY = Spec.Width * 0.5f;
	if (HX - In < 300.f || HY - In < 300.f) return;
	const float X0 = -HX + In, X1 = HX - In, Y0 = -HY + In, Y1 = HY - In;
	const bool bWarehouse = Spec.Kind == TEXT("warehouse");
	const bool bLobby = Spec.Kind == TEXT("tower") || Spec.Kind == TEXT("hotel") || Spec.Kind == TEXT("condo");
	const bool bOffice = Spec.Kind == TEXT("office") || Spec.Kind == TEXT("tower");

	UMaterialInterface* WallMats[] = { M.Plaster.Get(), M.Beige.Get(), M.Stucco.Get() };
	UMaterialInterface* RoomWall = WallMats[Rng.RandRange(0, 2)];
	UMaterialInterface* RoomFloor = bOffice ? M.Granite.Get() : M.Terrazzo.Get();
	UMaterialInterface* Ceiling = M.Stucco.Get();

	// ---- stair / lift core against the back facade
	float MaxRise = 0.f;
	for (const FVector2D& S : Storeys) MaxRise = FMath::Max(MaxRise, float(S.Y - S.X));
	int32 Steps = FMath::CeilToInt(MaxRise / 18.f);
	float FlightL = Steps * StepRun;
	const float MaxCore = FMath::Max(400.f, (X1 - X0) - 400.f);
	if (FlightL + 200.f > MaxCore)
	{
		FlightL = MaxCore - 200.f;
	}
	const float CX0 = X0, CX1 = X0 + FlightL + 200.f;
	const float CoreHalf = FMath::Min(300.f, (Y1 - Y0) * 0.5f - 60.f);
	const float CY0 = -CoreHalf, CY1 = CoreHalf;
	const float SX0 = CX0 + 100.f, SX1 = SX0 + FlightL;
	const float FY0 = CY0, FY1 = CY0 + FlightW;
	const float LandingMid = (FY1 + FMath::Min(CY1, FY1 + 230.f)) * 0.5f;
	const FBox2D StairHole(FVector2D(SX0, FY0), FVector2D(SX1, FY1));

	// ---- room grid along the facade
	TArray<float> Cuts; // partition Y positions
	{
		float Y = Y0;
		while (true)
		{
			const float W = Rng.FRandRange(420.f, 640.f);
			if (Y + W > Y1 - 300.f) break;
			Y += W;
			Cuts.Add(Y);
		}
	}
	const float CorrX0 = CX1 + CoreWallT, CorrX1 = CorrX0 + 180.f;
	const float FrontX0 = CorrX1 + WallT;
	const bool bHasFrontRooms = X1 - FrontX0 > 250.f;
	const bool bOpenPlan = bOffice && X1 - FrontX0 > 1200.f;

	for (int32 k = 0; k < Storeys.Num(); ++k)
	{
		const float ZB = Storeys[k].X, ZT = Storeys[k].Y;
		const float Floor = (k == 0) ? 5.f : ZB;
		const float CeilZ = ZT - SlabT;
		const bool bGround = k == 0;

		// floor slab (ground floor: thin finish on the pad), hole above the flight coming from below
		const FBox2D Area(FVector2D(X0 - LiningT, Y0 - LiningT), FVector2D(X1 + LiningT, Y1 + LiningT));
		if (bGround)
		{
			Slab(Area, FBox2D(ForceInit), Floor, 10.f, bWarehouse ? M.Concrete.Get() : (bLobby ? M.Granite.Get() : M.Terrazzo.Get()));
		}
		else
		{
			Slab(Area, StairHole, Floor, SlabT, RoomFloor);
			// painted ceiling skin under the slab
			Slab(Area, StairHole, Floor - SlabT + 0.5f, 2.f, Ceiling);
		}
		// ceiling under the next slab (top storey: under the roof)
		if (k == Storeys.Num() - 1)
		{
			Slab(Area, FBox2D(ForceInit), ZT, SlabT, Ceiling);
		}

		// --- core walls, lift shaft and the flight up to the next storey
		const float Z0 = Floor, Z1 = CeilZ;
		WallX(CY0 - CoreWallT, CY0, CX0, CX1 + CoreWallT, Z0, Z1, {}, DoorW, RoomWall);
		WallX(CY1, CY1 + CoreWallT, CX0, CX1 + CoreWallT, Z0, Z1, {}, DoorW, RoomWall);
		WallY(CX1, CX1 + CoreWallT, CY0, CY1, Z0, Z1, { LandingMid }, DoorW + 20.f, RoomWall);
		if (CY1 - (FY1 + 230.f) > 150.f)
		{
			// lift shaft at the back of the landing side, steel doors facing the landing
			const float LY0 = FY1 + 230.f;
			Box(FVector(CX0, LY0, Z0), FVector(CX0 + 240.f, CY1, Z1), M.Concrete.Get());
			Box(FVector(CX0 + 240.f, LY0 + 30.f, Z0), FVector(CX0 + 244.f, CY1 - 30.f, Z0 + DoorH), M.Metal.Get());
		}
		if (k < Storeys.Num() - 1)
		{
			const float Rise = Storeys[k + 1].X - Floor;
			const int32 N = FMath::Max(1, FMath::RoundToInt(FlightL / StepRun));
			const float R = Rise / N, Run = FlightL / N;
			for (int32 s = 0; s < N; ++s)
			{
				// step s: front (low) end at SX1, climbing towards the back
				const float XA = SX1 - (s + 1) * Run, XB = SX1 - s * Run;
				const float Top = Floor + (s + 1) * R;
				Box(FVector(XA, FY0, Top - R - 20.f), FVector(XB, FY1, Top), M.Concrete.Get());
			}
			// railing between the flight and the landing
			Box(FVector(SX0, FY1, Floor), FVector(SX1, FY1 + 5.f, Floor + 100.f), M.Metal.Get());
		}

		// --- floor plan
		if (bWarehouse || (bGround && !bLobby))
		{
			// one hall: shop on the ground floor (warehouse: storage racks everywhere)
			const float HX0 = CX1 + CoreWallT;
			if (HX0 + 400.f < X1)
			{
				if (!bWarehouse)
				{
					// counter facing the entrance
					Box(FVector(HX0 + 120.f, -180.f, Floor), FVector(HX0 + 185.f, 180.f, Floor + 95.f), M.Granite.Get());
				}
				const float RackH = bWarehouse ? 420.f : 180.f;
				for (float Y = Y0 + 160.f; Y < Y1 - 160.f; Y += bWarehouse ? 320.f : 230.f)
				{
					if (FMath::Abs(Y) < 170.f) continue; // aisle from the door
					Box(FVector(HX0 + 330.f, Y - 25.f, Floor), FVector(X1 - 220.f, Y + 25.f, Floor + RackH), M.Metal.Get());
				}
			}
			continue;
		}
		if (bGround && bLobby)
		{
			// lobby with a reception desk
			Box(FVector(CX1 + 220.f, -250.f, Floor), FVector(CX1 + 290.f, 250.f, Floor + 105.f), M.Granite.Get());
			continue;
		}

		// corridor wall on the core side (doors into the back rooms) and on the street side (front rooms)
		TArray<float> BackDoors, FrontDoors;
		float Prev = Y0;
		TArray<float> Edges = Cuts;
		Edges.Add(Y1);
		for (float E : Edges)
		{
			const float Mid = (Prev + E) * 0.5f;
			const float DoorAt = FMath::Clamp(Prev + 90.f, Prev + 70.f, E - 70.f);
			if (Mid < CY0 - CoreWallT - 80.f || Mid > CY1 + CoreWallT + 80.f) BackDoors.Add(FMath::Abs(Mid) < CoreHalf ? Mid : DoorAt);
			FrontDoors.Add(DoorAt);
			Prev = E;
		}
		// back wall of the corridor, left and right of the core
		{
			TArray<float> L, R;
			for (float D : BackDoors) (D < 0 ? L : R).Add(D);
			if (CY0 - CoreWallT - Y0 > 100.f) WallY(CX1, CX1 + WallT, Y0, CY0 - CoreWallT, Z0, Z1, L, DoorW, RoomWall);
			if (Y1 - (CY1 + CoreWallT) > 100.f) WallY(CX1, CX1 + WallT, CY1 + CoreWallT, Y1, Z0, Z1, R, DoorW, RoomWall);
		}
		if (bHasFrontRooms && !bOpenPlan)
		{
			WallY(CorrX1, FrontX0, Y0, Y1, Z0, Z1, FrontDoors, DoorW, RoomWall);
		}
		// partitions between rooms (front side always, back side outside the core)
		for (float C : Cuts)
		{
			if (bHasFrontRooms && !bOpenPlan)
			{
				WallX(C - WallT * 0.5f, C + WallT * 0.5f, FrontX0, X1, Z0, Z1, {}, DoorW, RoomWall);
			}
			if (C < CY0 - CoreWallT - 10.f || C > CY1 + CoreWallT + 10.f)
			{
				WallX(C - WallT * 0.5f, C + WallT * 0.5f, X0, CX1, Z0, Z1, {}, DoorW, RoomWall);
			}
		}
		if (bOpenPlan)
		{
			// rows of desks in the open office
			for (float X = FrontX0 + 250.f; X < X1 - 200.f; X += 320.f)
			{
				for (float Y = Y0 + 150.f; Y < Y1 - 300.f; Y += 360.f)
				{
					Box(FVector(X, Y, Floor + 72.f), FVector(X + 80.f, Y + 160.f, Floor + 76.f), M.Beige.Get());
					Box(FVector(X + 35.f, Y + 75.f, Floor), FVector(X + 45.f, Y + 85.f, Floor + 72.f), M.Metal.Get());
				}
			}
		}
	}

	// ---- inner skin of the outer walls, cut around every window of the facade module behind it
	auto Lining = [&](const FVector& N, float T0, float T1, float Z0, float Z1, float D0, float D1, UMaterialInterface* Mat)
	{
		// N = outward axis (+-X / +-Y); T = coordinate along the wall; D = distance outward from the interior edge
		if (T1 - T0 < 1.f || Z1 - Z0 < 1.f || D1 - D0 < 0.5f) return;
		if (FMath::Abs(N.X) > 0.5f)
		{
			const float E = N.X > 0 ? X1 : X0, S = N.X > 0 ? 1.f : -1.f;
			const float A = E + S * D0, B = E + S * D1;
			Box(FVector(FMath::Min(A, B), T0, Z0), FVector(FMath::Max(A, B), T1, Z1), Mat);
		}
		else
		{
			const float E = N.Y > 0 ? Y1 : Y0, S = N.Y > 0 ? 1.f : -1.f;
			const float A = E + S * D0, B = E + S * D1;
			Box(FVector(T0, FMath::Min(A, B), Z0), FVector(T1, FMath::Max(A, B), Z1), Mat);
		}
	};
	const float TopZ = Storeys.Last().Y;
	for (const FBlyskuchPlacedPiece& P : Pieces)
	{
		const float PZ = P.Xf.GetTranslation().Z;
		if (PZ >= TopZ - 1.f) continue; // crown / parapet above the last ceiling
		const float PH = FMath::Min(float(P.Box.Max.Z), TopZ - PZ);
		auto Emit = [&](const FVector& LocalN, float LocalT0, float LocalT1, bool bAlongY)
		{
			// LocalN = outward normal in mesh space; the face spans LocalT0..LocalT1 along mesh Y (or X)
			FVector N = P.Xf.TransformVectorNoScale(LocalN);
			N = FVector(FMath::RoundToFloat(N.X), FMath::RoundToFloat(N.Y), 0.f);
			const bool bX = FMath::Abs(N.X) > 0.5f;
			auto Along = [&](float V)
			{
				const FVector W = P.Xf.TransformPosition(bAlongY ? FVector(0.f, V, 0.f) : FVector(V, 0.f, 0.f));
				return bX ? float(W.Y) : float(W.X);
			};
			const float Lo = bX ? Y0 - LiningT : X0 - LiningT, Hi = bX ? Y1 + LiningT : X1 + LiningT;
			float A = Along(LocalT0), B = Along(LocalT1);
			if (A > B) Swap(A, B);
			A = FMath::Max(A, Lo);
			B = FMath::Min(B, Hi);
			if (B - A < 1.f) return;
			if (P.bCorner || !P.Openings || P.Openings->Num() == 0)
			{
				Lining(N, A, B, PZ, PZ + PH, 0.f, LiningT, RoomWall);
				return;
			}
			// openings along the wall, in building coordinates
			TArray<FBlyskuchOpening> Ops;
			for (const FBlyskuchOpening& O : *P.Openings)
			{
				float OA = Along(O.Y0), OB = Along(O.Y1);
				if (OA > OB) Swap(OA, OB);
				OA = FMath::Max(OA, A);
				OB = FMath::Min(OB, B);
				if (OB - OA < 20.f) continue;
				FBlyskuchOpening W = O;
				W.Y0 = OA;
				W.Y1 = OB;
				Ops.Add(W);
			}
			Ops.Sort([](const FBlyskuchOpening& L, const FBlyskuchOpening& R) { return L.Y0 < R.Y0; });
			float Cur = A;
			for (const FBlyskuchOpening& O : Ops)
			{
				if (O.Y0 < Cur) continue;
				const float Z0 = PZ + FMath::Max(0.f, O.Z0), Z1 = PZ + FMath::Min(PH, O.Z1);
				Lining(N, Cur, O.Y0, PZ, PZ + PH, 0.f, LiningT, RoomWall);
				Lining(N, O.Y0, O.Y1, PZ, Z0, 0.f, LiningT, RoomWall);      // under the window
				Lining(N, O.Y0, O.Y1, Z1, PZ + PH, 0.f, LiningT, RoomWall); // over the window
				// reveal from the skin out to the glass (distance outward from the interior edge), and a window board
				const float Glass = FMath::Clamp(In + O.GlassX - 2.f, LiningT + 1.f, In - 2.f);
				Lining(N, O.Y0, O.Y0 + 5.f, Z0, Z1, LiningT, Glass, RoomWall);
				Lining(N, O.Y1 - 5.f, O.Y1, Z0, Z1, LiningT, Glass, RoomWall);
				Lining(N, O.Y0, O.Y1, Z1 - 5.f, Z1, LiningT, Glass, RoomWall);
				Lining(N, O.Y0 - 4.f, O.Y1 + 4.f, Z0 - 3.f, Z0, -6.f, Glass, M.Stucco.Get());
				Cur = O.Y1;
			}
			Lining(N, Cur, B, PZ, PZ + PH, 0.f, LiningT, RoomWall);
		};
		if (P.bCorner)
		{
			// a corner closes the start of this side (+X face, Y 0..c) and the end of the previous one (-Y face, X -c..0)
			const float C = FMath::Max(0.f, float(P.Box.Max.Y));
			Emit(FVector(1, 0, 0), 0.f, C, true);
			Emit(FVector(0, -1, 0), -C, 0.f, false);
		}
		else
		{
			Emit(FVector(1, 0, 0), P.Box.Min.Y, P.Box.Max.Y, true);
		}
	}

	// ---- ceiling lamps (fixtures everywhere; real lights only on the storey the viewer is on)
	for (int32 k = 0; k < Storeys.Num(); ++k)
	{
		const float LampZ = Storeys[k].Y - SlabT;
		TArray<FVector> Spots;
		const float StepX = 420.f, StepY = 450.f;
		for (float X = X0 + StepX * 0.5f; X < X1; X += StepX)
		{
			for (float Y = Y0 + StepY * 0.5f; Y < Y1; Y += StepY)
			{
				if (X < CX1 + CoreWallT && Y > CY0 - 60.f && Y < CY1 + 60.f) continue; // inside the core
				Spots.Add(FVector(X, Y, LampZ));
			}
		}
		Spots.Add(FVector((CX0 + CX1) * 0.5f, LandingMid, LampZ));
		for (const FVector& L : Spots)
		{
			Box(L + FVector(-40.f, -40.f, -4.f), L + FVector(40.f, 40.f, 0.f), M.Lamp.Get());
			Lamps.Add(FVector4f(L.X, L.Y, L.Z - 15.f, float(k)));
		}
		StoreyZ.Add(FVector2f(Storeys[k].X, Storeys[k].Y));
	}
	Footprint = FBox2f(FVector2f(-HX, -HY), FVector2f(HX, HY));
	Flush();
}

void ABlyskuchInterior::UpdateLights(const FVector& ViewWorld)
{
	const FVector V = BuildingToActor.InverseTransformPosition(GetActorTransform().InverseTransformPosition(ViewWorld));
	int32 Want = -1;
	if (V.X > Footprint.Min.X - 100.f && V.X < Footprint.Max.X + 100.f && V.Y > Footprint.Min.Y - 100.f && V.Y < Footprint.Max.Y + 100.f)
	{
		for (int32 k = 0; k < StoreyZ.Num(); ++k)
		{
			if (V.Z >= StoreyZ[k].X - 50.f && V.Z < StoreyZ[k].Y) Want = k;
		}
	}
	if (Want == LitStorey) return;
	for (UPointLightComponent* L : Lights)
	{
		if (L) L->DestroyComponent();
	}
	Lights.Reset();
	LitStorey = Want;
	if (Want < 0) return;
	for (const FVector4f& L : Lamps)
	{
		if (int32(L.W) != Want) continue;
		UPointLightComponent* C = NewObject<UPointLightComponent>(this);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(Root);
		C->SetRelativeLocation(BuildingToActor.TransformPosition(FVector(L.X, L.Y, L.Z)));
		C->SetIntensityUnits(ELightUnits::Lumens);
		C->SetIntensity(1400.f);
		C->SetAttenuationRadius(900.f);
		C->SetLightColor(FLinearColor(1.f, 0.88f, 0.74f));
		C->SetSourceRadius(25.f);
		C->SetCastShadows(true);
		C->RegisterComponent();
		Lights.Add(C);
	}
}


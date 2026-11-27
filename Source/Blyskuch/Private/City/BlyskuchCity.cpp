#include "City/BlyskuchCity.h"

#include "City/BlyskuchBuildings.h"
#include "City/BlyskuchCityMeshes.h"
#include "City/BlyskuchInterior.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Materials/MaterialInterface.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchCityStream, Log, All);

namespace
{
	// must match KINDS in Tools/city/city_lots.py
	const TCHAR* KindNames[] = { TEXT("tower"), TEXT("office"), TEXT("hotel"), TEXT("condo"), TEXT("midrise"),
		TEXT("apartment"), TEXT("deco"), TEXT("warehouse"), TEXT("house"),
		TEXT("airport"), TEXT("stadium"), TEXT("hospital"), TEXT("school"), TEXT("fire"), TEXT("police"), TEXT("weather"),
		TEXT("pier"), TEXT("port"), TEXT("gas"), TEXT("motel"), TEXT("diner"), TEXT("barn"), TEXT("panel"), TEXT("tree"), TEXT("hero") };
	constexpr int32 NumKinds = UE_ARRAY_COUNT(KindNames);
	constexpr int32 FirstSpecial = 9;
	constexpr int32 PanelKind = 22;     // Northfield panel housing: catalog building, not a special site
	constexpr int32 TreeKind = 23;      // town tree: W = scale, floors = species index (Tools/world/town_mesh.py SPECIES)
	bool IsSite(const FString& K)
	{
		return K == TEXT("airport") || K == TEXT("stadium") || K == TEXT("port") || K == TEXT("pier") || K == TEXT("weather") ||
			K == TEXT("barn");
	}
	float SetbackFor(int32 Kind)
	{
		switch (Kind)
		{
		case 0: case 1: case 3: return 5.f;
		case 2: return 4.f;
		case 4: case 5: return 1.5f;
		case 6: return 0.6f;
		case 8: return 6.f;
		default: return 4.f;
		}
	}

	struct FRule
	{
		float FloorH;    // m per floor
		float Front;     // setback from the street (m)
		float Side;      // gap to each neighbour (m)
		float MaxDepth;  // m
	};
	FRule RuleFor(int32 Kind)
	{
		switch (Kind)
		{
		case 0: return { 3.7f, 5.f, 3.5f, 60.f };   // tower
		case 1: return { 3.8f, 4.f, 2.5f, 40.f };   // office
		case 2: return { 3.4f, 6.f, 5.f, 24.f };    // hotel
		case 3: return { 3.2f, 6.f, 5.f, 22.f };    // condo
		case 4: return { 3.4f, 1.f, 0.8f, 26.f };   // midrise
		case 5: return { 3.1f, 2.5f, 1.2f, 18.f };  // apartment
		case 6: return { 3.5f, 0.5f, 0.25f, 17.f }; // deco row buildings
		case 8: return { 3.0f, 6.f, 1.5f, 20.f };   // house
		default: return { 4.5f, 6.f, 5.f, 80.f };  // warehouse
		}
	}
}

ABlyskuchCity::ABlyskuchCity()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.25f;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Static);
	RootComponent = Root;
}

void ABlyskuchCity::BeginPlay()
{
	Super::BeginPlay();
	LoadLots();
	BuildProxies();
}

FIntPoint ABlyskuchCity::CellOf(const FVector& P) const
{
	return FIntPoint(FMath::FloorToInt(P.X / CellSize), FMath::FloorToInt(P.Y / CellSize));
}

FVector ABlyskuchCity::CellCenter(const FIntPoint& C) const
{
	return FVector((C.X + 0.5) * CellSize, (C.Y + 0.5) * CellSize, 0.0);
}

void ABlyskuchCity::LoadLots()
{
	TArray<uint8> Data;
	const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/Lots.bin");
	if (!FFileHelper::LoadFileToArray(Data, *File) || Data.Num() < 4)
	{
		UE_LOG(LogBlyskuchCityStream, Error, TEXT("cannot read %s"), *File);
		return;
	}
	const int32 Count = *reinterpret_cast<const int32*>(Data.GetData());
	const int32 Rec = 9 * 4;
	if (Data.Num() < 4 + Count * Rec) return;
	Lots.Reserve(Count);
	for (int32 i = 0; i < Count; ++i)
	{
		const uint8* P = Data.GetData() + 4 + i * Rec;
		const float* F = reinterpret_cast<const float*>(P);
		const int32* I = reinterpret_cast<const int32*>(P + 24);
		const int32 Kind = FMath::Clamp(I[1], 0, NumKinds - 1);
		if (Kind == TreeKind)
		{
			FBlyskuchCityCatalog& TC = FBlyskuchCityCatalog::Get();
			const int32 TV = TC.IsValid() ? TC.PickTree(I[0], I[2]) : -1;
			if (TV < 0) continue;
			FLot L;
			L.bTree = true;
			L.Variant = TV;
			L.Xf = FTransform(FRotator(0.f, F[5], 0.f), FVector(F[0], F[1], F[2]) * 100.0, FVector(F[3]));
			L.Spec.Center = L.Xf.GetLocation();
			const int32 Index = Lots.Add(L);
			Cells.FindOrAdd(CellOf(L.Spec.Center)).Lots.Add(Index);
			continue;
		}
		const FRule R = RuleFor(Kind);
		const float W = F[3], D = F[4], Yaw = F[5];
		const float BW = FMath::Max(8.f, W - 2.f * R.Side);
		const float BD = FMath::Max(8.f, FMath::Min(D - R.Front - 2.f, R.MaxDepth));
		const FRotator Rot(0.f, Yaw, 0.f);
		// lot centre -> building centre pushed to the street side
		const FVector Fwd = Rot.Vector();
		const FVector C = FVector(F[0], F[1], F[2]) * 100.0 + Fwd * ((D * 0.5f - R.Front - BD * 0.5f) * 100.f);

		FLot L;
		L.Spec.Center = C;
		L.Spec.Yaw = Yaw;
		L.Spec.Width = BW * 100.f;
		L.Spec.Depth = BD * 100.f;
		L.Spec.Height = FMath::Max(1, I[0]) * R.FloorH * 100.f;
		L.Spec.Kind = KindNames[Kind];
		L.Spec.Seed = I[2];
		// hand-made catalog building for this lot
		FBlyskuchCityCatalog& Cat = FBlyskuchCityCatalog::Get();
		const FString KindName = KindNames[Kind];
		FVector Anchor = C;
		if (Cat.IsValid())
		{
			L.Variant = (Kind >= FirstSpecial && Kind != PanelKind) ? Cat.FindSpecial(KindName) : Cat.Pick(KindName, W, D, I[0], I[2]);
		}
		if (L.Variant >= 0)
		{
			const FBlyskuchCityVariant& V = Cat.Variant(L.Variant);
			const FVector Lot(F[0] * 100.0, F[1] * 100.0, F[2] * 100.0);
			if (IsSite(KindName))
			{
				L.Xf = FTransform(Rot, Lot);
			}
			else if (Kind == PanelKind)
			{
				// slabs / point towers stand centred on their planned footprint
				const FVector Right = Rot.RotateVector(FVector(0, 1, 0));
				const FVector BC = V.Bounds.GetCenter();
				L.Xf = FTransform(Rot, Lot - Fwd * BC.X - Right * BC.Y);
			}
			else
			{
				const FVector Right = Rot.RotateVector(FVector(0, 1, 0));
				// squeeze a slightly too wide building into its lot (deco hotels), never below 82 %
				// (the hero's house owns its whole lot, with garden and trees, and is never squeezed)
				const float Sy = KindName == TEXT("hero") ? 1.f :
					FMath::Clamp((W - 0.3f) * 100.f / FMath::Max(1.0, V.Bounds.GetSize().Y), 0.82f, 1.f);
				FVector Pivot = Lot + Fwd * ((D * 0.5f - SetbackFor(Kind)) * 100.f);
				Pivot -= Fwd * FMath::Max(0.0, V.Bounds.Max.X);
				Pivot -= Right * (V.Bounds.GetCenter().Y * Sy);
				L.Xf = FTransform(Rot, Pivot, FVector(1.f, Sy, 1.f));
			}
			L.RealHeight = V.Bounds.Max.Z;
			if (KindName == TEXT("hero"))
			{
				HomeXf = L.Xf;
				bHasHome = true;
			}
			Anchor = L.Xf.TransformPosition(V.Bounds.GetCenter() * FVector(1, 1, 0));
			L.Spec.Center = Anchor;
			L.Spec.Width = V.Bounds.GetSize().Y;
			L.Spec.Depth = V.Bounds.GetSize().X;
			L.Spec.Height = V.Bounds.Max.Z;
		}
		else if (Kind >= 8)
		{
			continue;
		}
		else
		{
			L.RealHeight = ABlyskuchBuildingCluster::ResolveHeight(L.Spec);
		}
		const int32 Index = Lots.Add(L);
		Cells.FindOrAdd(CellOf(Anchor)).Lots.Add(Index);
	}
	{
		// lots with no hand-made building fall back to the kit facades (ABlyskuchBuildingCluster)
		TMap<FString, int32> Fallback;
		for (const FLot& L : Lots) if (!L.bTree && L.Variant < 0) Fallback.FindOrAdd(L.Spec.Kind)++;
		FString F;
		for (const TPair<FString, int32>& P : Fallback) F += FString::Printf(TEXT(" %s=%d"), *P.Key, P.Value);
		UE_LOG(LogBlyskuchCityStream, Display, TEXT("city: %d lots in %d cells, kit fallback:%s"), Lots.Num(), Cells.Num(), F.IsEmpty() ? TEXT(" none") : *F);
	}
}

void ABlyskuchCity::BuildProxies()
{
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UMaterialInterface* Mat = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Materials/MI_Concrete_Bridge.MI_Concrete_Bridge"));
	if (!Cube) return;
	for (TPair<FIntPoint, FCell>& KV : Cells)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(Cube);
		if (Mat) C->SetMaterial(0, Mat);
		C->SetMobility(EComponentMobility::Static);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetupAttachment(Root);
		C->RegisterComponent();
		TArray<FTransform> T;
		for (int32 Li : KV.Value.Lots)
		{
			const FLot& L = Lots[Li];
			if (L.bTree) continue;
			if (L.Variant >= 0)
			{
				const FBox& Bx = FBlyskuchCityCatalog::Get().Variant(L.Variant).Bounds;
				T.Add(FTransform(L.Xf.GetRotation(), L.Xf.TransformPosition(Bx.GetCenter()) - GetActorLocation(), Bx.GetSize() / 100.f * L.Xf.GetScale3D()));
				continue;
			}
			const FVector Pos = L.Spec.Center + FVector(0, 0, L.RealHeight * 0.5f);
			T.Add(FTransform(FRotator(0.f, L.Spec.Yaw, 0.f), Pos - GetActorLocation(),
				FVector(L.Spec.Depth / 100.f, L.Spec.Width / 100.f, L.RealHeight / 100.f)));
		}
		C->AddInstances(T, false, false, false);
		KV.Value.Proxy = C;
		ProxyComponents.Add(C);
	}
}

void ABlyskuchCity::SetFull(const FIntPoint& Key, FCell& Cell, bool bFull)
{
	if (bFull == Cell.Full.IsValid()) return;
	if (bFull)
	{
		ABlyskuchMeshCluster* M = GetWorld()->SpawnActor<ABlyskuchMeshCluster>(CellCenter(Key), FRotator::ZeroRotator);
		TArray<FBlyskuchBuildingSpec> Specs;
		for (int32 Li : Cell.Lots)
		{
			if (Lots[Li].Variant >= 0 && M) M->AddBuilding(Lots[Li].Variant, Lots[Li].Xf);
			else Specs.Add(Lots[Li].Spec);
		}
		if (M) M->Finish();
		Cell.Mesh = M;
		ABlyskuchBuildingCluster* A = nullptr;
		if (Specs.Num())
		{
			A = GetWorld()->SpawnActor<ABlyskuchBuildingCluster>(CellCenter(Key), FRotator::ZeroRotator);
			if (A) A->AddBuildings(Specs);
		}
		Cell.Full = A ? static_cast<AActor*>(A) : static_cast<AActor*>(M);
		if (Cell.Proxy) Cell.Proxy->SetVisibility(false);
	}
	else
	{
		if (Cell.Full.IsValid()) Cell.Full->Destroy();
		if (Cell.Mesh.IsValid()) Cell.Mesh->Destroy();
		Cell.Full.Reset();
		Cell.Mesh.Reset();
		if (Cell.Proxy) Cell.Proxy->SetVisibility(true);
	}
}

FVector ABlyskuchCity::ViewLocation() const
{
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager) return PC->PlayerCameraManager->GetCameraLocation();
	}
	return FVector::ZeroVector;
}

void ABlyskuchCity::BuildAround(const FVector& Location)
{
	for (TPair<FIntPoint, FCell>& KV : Cells)
	{
		const double D = FVector::Dist2D(CellCenter(KV.Key), Location);
		if (D < DetailRadius) SetFull(KV.Key, KV.Value, true);
		else if (D > DetailRadius + CellSize) SetFull(KV.Key, KV.Value, false);
	}
	UpdateInteriors(Location, 1000);
}

void ABlyskuchCity::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const FVector V = ViewLocation();
	// at most a couple of new detailed cells per tick, nearest first
	TArray<TPair<double, FIntPoint>> Want;
	for (TPair<FIntPoint, FCell>& KV : Cells)
	{
		const double D = FVector::Dist2D(CellCenter(KV.Key), V);
		if (D > DetailRadius + CellSize)
		{
			SetFull(KV.Key, KV.Value, false);
		}
		else if (D < DetailRadius && !KV.Value.Full.IsValid())
		{
			Want.Add({ D, KV.Key });
		}
	}
	Want.Sort([](const TPair<double, FIntPoint>& A, const TPair<double, FIntPoint>& B) { return A.Key < B.Key; });
	for (int32 i = 0; i < FMath::Min(2, Want.Num()); ++i)
	{
		SetFull(Want[i].Value, Cells[Want[i].Value], true);
	}
	UpdateInteriors(V, 2);
}

void ABlyskuchCity::UpdateInteriors(const FVector& View, int32 MaxNew)
{
	// drop the far ones
	for (auto It = Interiors.CreateIterator(); It; ++It)
	{
		const FLot& L = Lots[It.Key()];
		if (!It.Value().IsValid() || FVector::Dist(L.Spec.Center, View) > InteriorRadius * 1.6f)
		{
			if (It.Value().IsValid()) It.Value()->Destroy();
			It.RemoveCurrent();
		}
	}
	for (TPair<int32, TWeakObjectPtr<ABlyskuchInterior>>& KV : Interiors)
	{
		if (KV.Value.IsValid()) KV.Value->UpdateLights(View);
	}
	// add the near ones, nearest first
	TArray<TPair<double, int32>> Want;
	const FIntPoint C = CellOf(View);
	for (int32 dx = -1; dx <= 1; ++dx)
	{
		for (int32 dy = -1; dy <= 1; ++dy)
		{
			const FCell* Cell = Cells.Find(C + FIntPoint(dx, dy));
			if (!Cell) continue;
			for (int32 Li : Cell->Lots)
			{
				if (Lots[Li].Variant >= 0) continue;     // hand-made buildings carry their own interiors
				const double D = FVector::Dist(Lots[Li].Spec.Center, View);
				if (D < InteriorRadius && !Interiors.Contains(Li)) Want.Add({ D, Li });
			}
		}
	}
	Want.Sort([](const TPair<double, int32>& A, const TPair<double, int32>& B) { return A.Key < B.Key; });
	for (int32 i = 0; i < FMath::Min(MaxNew, Want.Num()); ++i)
	{
		ABlyskuchInterior* A = GetWorld()->SpawnActor<ABlyskuchInterior>(Lots[Want[i].Value].Spec.Center, FRotator::ZeroRotator);
		if (!A) continue;
		A->Build(Lots[Want[i].Value].Spec);
		Interiors.Add(Want[i].Value, A);
	}
}

bool ABlyskuchCity::HomePoint(const FVector& B, FVector& OutWorld) const
{
	if (!bHasHome) return false;
	// builder (bx, by, bz) m -> catalog local (-by, -bx, bz) cm (Tools/city/export_ue.py, hero_shots.py)
	OutWorld = HomeXf.TransformPosition(FVector(-B.Y, -B.X, B.Z) * 100.0);
	return true;
}

bool ABlyskuchCity::FindNearestSpec(const FVector& P, FBlyskuchBuildingSpec& Out) const
{
	double Best = 20000.0;
	int32 BestI = -1;
	const FIntPoint C = CellOf(P);
	for (int32 dx = -1; dx <= 1; ++dx)
	{
		for (int32 dy = -1; dy <= 1; ++dy)
		{
			const FCell* Cell = Cells.Find(C + FIntPoint(dx, dy));
			if (!Cell) continue;
			for (int32 Li : Cell->Lots)
			{
				if (Lots[Li].bTree) continue;
				const double D = FVector::Dist2D(Lots[Li].Spec.Center, P);
				if (D < Best) { Best = D; BestI = Li; }
			}
		}
	}
	if (BestI < 0) return false;
	Out = Lots[BestI].Spec;
	return true;
}

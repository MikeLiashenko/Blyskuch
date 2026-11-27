#include "City/BlyskuchCityMeshes.h"

#include "Components/HierarchicalInstancedStaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerController.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchCityMeshes, Log, All);

FBlyskuchCityCatalog& FBlyskuchCityCatalog::Get()
{
	static FBlyskuchCityCatalog Instance;
	return Instance;
}

FBlyskuchCityCatalog::FBlyskuchCityCatalog()
{
	FString Text;
	const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/CityCatalog.json");
	if (!FFileHelper::LoadFileToString(Text, *File))
	{
		UE_LOG(LogBlyskuchCityMeshes, Warning, TEXT("no %s - city uses the old kits"), *File);
		return;
	}
	TSharedPtr<FJsonObject> Root;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root.IsValid()) return;
	for (const TSharedPtr<FJsonValue>& BV : Root->GetArrayField(TEXT("buildings")))
	{
		const TSharedPtr<FJsonObject> B = BV->AsObject();
		FBlyskuchCityVariant V;
		V.Name = B->GetStringField(TEXT("name"));
		for (const TSharedPtr<FJsonValue>& K : B->GetArrayField(TEXT("kinds"))) V.Kinds.Add(K->AsString());
		B->TryGetStringField(TEXT("special"), V.Special);
		double Fl = 0;
		if (B->TryGetNumberField(TEXT("floors"), Fl)) V.Floors = int32(Fl);
		const TArray<TSharedPtr<FJsonValue>>& Bd = B->GetArrayField(TEXT("bounds"));
		if (Bd.Num() == 6)
		{
			V.Bounds = FBox(FVector(Bd[0]->AsNumber(), Bd[1]->AsNumber(), Bd[2]->AsNumber()),
				FVector(Bd[3]->AsNumber(), Bd[4]->AsNumber(), Bd[5]->AsNumber()));
		}
		for (const TSharedPtr<FJsonValue>& PV : B->GetArrayField(TEXT("parts")))
		{
			const TSharedPtr<FJsonObject> P = PV->AsObject();
			FBlyskuchCityPart Part;
			Part.MeshPath = P->GetStringField(TEXT("mesh"));
			Part.bGlass = P->GetBoolField(TEXT("glass"));
			for (const TSharedPtr<FJsonValue>& XV : P->GetArrayField(TEXT("xf")))
			{
				const TSharedPtr<FJsonObject> X = XV->AsObject();
				const TArray<TSharedPtr<FJsonValue>>& L = X->GetArrayField(TEXT("loc"));
				const float S = X->GetNumberField(TEXT("scale"));
				Part.Xf.Add(FTransform(FRotator(0.f, X->GetNumberField(TEXT("yaw")), 0.f),
					FVector(L[0]->AsNumber(), L[1]->AsNumber(), L[2]->AsNumber()), FVector(S)));
			}
			V.Parts.Add(MoveTemp(Part));
		}
		const TArray<TSharedPtr<FJsonValue>>* DoorArr = nullptr;
		if (B->TryGetArrayField(TEXT("doors"), DoorArr))
		{
			auto Vec = [](const TSharedPtr<FJsonObject>& O, const TCHAR* F)
			{
				const TArray<TSharedPtr<FJsonValue>>& A = O->GetArrayField(F);
				return A.Num() == 3 ? FVector(A[0]->AsNumber(), A[1]->AsNumber(), A[2]->AsNumber()) : FVector::ZeroVector;
			};
			for (const TSharedPtr<FJsonValue>& DV : *DoorArr)
			{
				const TSharedPtr<FJsonObject> D = DV->AsObject();
				FBlyskuchCityDoor Door;
				Door.LeafPath = D->GetStringField(TEXT("leaf"));
				Door.P0 = Vec(D, TEXT("p0"));
				Door.P1 = Vec(D, TEXT("p1"));
				Door.Pn = Vec(D, TEXT("pn"));
				V.Doors.Add(Door);
			}
		}
		Variants.Add(MoveTemp(V));
	}
	UE_LOG(LogBlyskuchCityMeshes, Display, TEXT("city catalog: %d variants"), Variants.Num());
}

int32 FBlyskuchCityCatalog::Pick(const FString& Kind, float LotW, float LotD, int32 Floors, int32 Seed) const
{
	TArray<int32> Fit, Any;
	if (Kind == TEXT("panel"))
	{
		// widest slab that fits the planned length, nearest storey count; seed picks among equals
		int32 Best = -1;
		float BestScore = 1e9f;
		for (int32 i = 0; i < Variants.Num(); ++i)
		{
			const FBlyskuchCityVariant& V = Variants[i];
			if (!V.Kinds.Contains(Kind)) continue;
			const FVector S = V.Bounds.GetSize() / 100.f;
			if (S.Y > LotW - 1.f || S.X > LotD + 2.f) continue;
			const float Score = FMath::Abs(V.Floors - Floors) * 30.f + (LotW - S.Y) + ((i * 7919 + Seed) & 7) * 0.01f;
			if (Score < BestScore) { BestScore = Score; Best = i; }
		}
		return Best;
	}
	if (Kind == TEXT("deco") && FMath::Abs(Seed) % 10 < 8)
	{
		// Ocean Drive hotels: they may be squeezed up to 18 % in width (see WidthScale), so allow a wider fit
		TArray<int32> Deco;
		for (int32 i = 0; i < Variants.Num(); ++i)
		{
			const FVector S = Variants[i].Bounds.GetSize() / 100.f;
			if (Variants[i].Name.StartsWith(TEXT("SM_Deco_")) && S.Y * 0.82f <= LotW - 0.3f && S.X <= LotD - 2.f) Deco.Add(i);
		}
		if (Deco.Num()) return Deco[(FMath::Abs(Seed) / 10) % Deco.Num()];
	}
	for (int32 i = 0; i < Variants.Num(); ++i)
	{
		const FBlyskuchCityVariant& V = Variants[i];
		if (!V.Kinds.Contains(Kind)) continue;
		Any.Add(i);
		const FVector S = V.Bounds.GetSize() / 100.f;
		if (S.Y <= LotW - 1.f && S.X <= LotD - 2.f) Fit.Add(i);
	}
	TArray<int32>& C = Fit.Num() ? Fit : Any;
	if (!C.Num()) return -1;
	const bool bTall = Floors >= 8 && (Kind == TEXT("tower") || Kind == TEXT("office") || Kind == TEXT("condo") || Kind == TEXT("hotel") ||
		Kind == TEXT("midrise"));
	if (bTall)
	{
		TArray<int32> Tall;
		for (int32 i : C) if (Variants[i].Floors >= 8) Tall.Add(i);
		if (Tall.Num())
		{
			Tall.Sort([&](int32 A, int32 B) { return FMath::Abs(Variants[A].Floors - Floors) < FMath::Abs(Variants[B].Floors - Floors); });
			return Tall[FMath::Abs(Seed) % FMath::Min(2, Tall.Num())];
		}
	}
	else
	{
		TArray<int32> Low;
		for (int32 i : C) if (Variants[i].Floors < 8) Low.Add(i);
		if (Low.Num()) return Low[FMath::Abs(Seed) % Low.Num()];
	}
	return C[FMath::Abs(Seed) % C.Num()];
}

int32 FBlyskuchCityCatalog::PickTree(int32 Species, int32 Seed) const
{
	// must match SPECIES in Tools/world/town_mesh.py
	static const TCHAR* Names[] = { TEXT("birch"), TEXT("linden"), TEXT("poplar"), TEXT("maple"), TEXT("spruce"), TEXT("palmfan"),
		TEXT("palmqueen") };
	constexpr int32 N = UE_ARRAY_COUNT(Names);
	if (TreeVariants.Num() != N)
	{
		TreeVariants.SetNum(N);
		for (int32 s = 0; s < N; ++s)
		{
			const FString Prefix = FString::Printf(TEXT("SM_Tree_%s_"), Names[s]);
			for (int32 i = 0; i < Variants.Num(); ++i)
			{
				if (Variants[i].Name.StartsWith(Prefix)) TreeVariants[s].Add(i);
			}
		}
	}
	if (Species < 0 || Species >= N || !TreeVariants[Species].Num()) return -1;
	return TreeVariants[Species][FMath::Abs(Seed) % TreeVariants[Species].Num()];
}

int32 FBlyskuchCityCatalog::FindSpecial(const FString& Name) const
{
	for (int32 i = 0; i < Variants.Num(); ++i)
	{
		if (Variants[i].Special == Name) return i;
	}
	return -1;
}

void FBlyskuchCityCatalog::EnsureLoaded(int32 I)
{
	for (FBlyskuchCityPart& P : Variants[I].Parts)
	{
		if (P.Mesh) continue;
		P.Mesh = LoadObject<UStaticMesh>(nullptr, *P.MeshPath);
		if (P.Mesh) P.Mesh->AddToRoot();
		else UE_LOG(LogBlyskuchCityMeshes, Warning, TEXT("missing mesh %s"), *P.MeshPath);
	}
	for (FBlyskuchCityDoor& D : Variants[I].Doors)
	{
		if (D.Leaf || D.LeafPath.IsEmpty()) continue;
		D.Leaf = LoadObject<UStaticMesh>(nullptr, *D.LeafPath);
		if (D.Leaf) D.Leaf->AddToRoot();
		else
		{
			UE_LOG(LogBlyskuchCityMeshes, Warning, TEXT("missing door leaf %s"), *D.LeafPath);
			D.LeafPath.Reset();
		}
	}
}

ABlyskuchMeshCluster::ABlyskuchMeshCluster()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;   // only clusters with doors tick
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void ABlyskuchMeshCluster::AddBuilding(int32 Index, const FTransform& World)
{
	FBlyskuchCityCatalog& Cat = FBlyskuchCityCatalog::Get();
	Cat.EnsureLoaded(Index);
	const FTransform ToLocal = GetActorTransform().Inverse();
	const bool bTree = Cat.Variant(Index).Kinds.Contains(TEXT("tree"));
	for (const FBlyskuchCityPart& P : Cat.Variant(Index).Parts)
	{
		if (!P.Mesh) continue;
		TArray<FTransform>& Arr = Pending.FindOrAdd(P.Mesh);
		for (const FTransform& X : P.Xf) Arr.Add(X * World * ToLocal);
		if (P.bGlass) Glass.Add(P.Mesh);
		if (bTree) NoCollide.Add(P.Mesh);
	}
	for (const FBlyskuchCityDoor& D : Cat.Variant(Index).Doors)
	{
		if (!D.Leaf) continue;
		const FVector H = World.TransformPosition(D.P0);
		const FVector E = World.TransformPosition(D.P1);
		const FVector In = World.TransformPosition(D.Pn);
		const FVector X = (E - H).GetSafeNormal();
		if (X.IsNearlyZero()) continue;
		// leaf frame: X along the width, Z up, +Y outside (the builders' wall frames are all proper rotations)
		const FMatrix R = FRotationMatrix::MakeFromXZ(X, FVector::UpVector);
		FDoor Door;
		Door.Leaf = D.Leaf;
		Door.Inward = (In - H).GetSafeNormal2D();
		const double Width = FVector::Dist(D.P0, D.P1);
		const float Scale = Width > 1.0 ? float(FVector::Dist(H, E) / Width) : 1.f;   // squeezed lots
		Door.Closed = FTransform(R.Rotator(), H, FVector(Scale, 1.f, 1.f));
		Door.Center = (H + E) * 0.5 + FVector(0, 0, 100.f);
		Doors.Add(Door);
		DoorBox += Door.Center;
	}
}

void ABlyskuchMeshCluster::Finish()
{
	for (TPair<UStaticMesh*, TArray<FTransform>>& KV : Pending)
	{
		UHierarchicalInstancedStaticMeshComponent* C = NewObject<UHierarchicalInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(KV.Key);
		C->SetMobility(EComponentMobility::Static);
		C->SetupAttachment(RootComponent);
		if (NoCollide.Contains(KV.Key))
		{
			C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		}
		else
		{
			C->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
			C->SetCollisionProfileName(TEXT("BlockAll"));
		}
		if (Glass.Contains(KV.Key))
		{
			C->SetCastShadow(false);
			C->SetCullDistances(0, 60000);
		}
		C->RegisterComponent();
		C->AddInstances(KV.Value, false, false, false);
		Comps.Add(C);
	}
	Pending.Reset();
	// door leaves: movable instances without collision (they swing open before Jack reaches them)
	TMap<UStaticMesh*, TArray<FTransform>> Leaves;
	for (FDoor& D : Doors)
	{
		TArray<FTransform>& Arr = Leaves.FindOrAdd(D.Leaf);
		D.Index = Arr.Num();
		Arr.Add(D.Closed);
	}
	TMap<UStaticMesh*, int32> LeafComp;
	for (TPair<UStaticMesh*, TArray<FTransform>>& KV : Leaves)
	{
		UHierarchicalInstancedStaticMeshComponent* C = NewObject<UHierarchicalInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(KV.Key);
		C->SetMobility(EComponentMobility::Movable);
		C->SetupAttachment(RootComponent);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCullDistances(0, 30000);
		C->RegisterComponent();
		C->AddInstances(KV.Value, false, true, false);   // world space
		LeafComp.Add(KV.Key, Comps.Add(C));
	}
	for (FDoor& D : Doors) D.Comp = LeafComp.FindRef(D.Leaf);
	if (Doors.Num())
	{
		DoorBox = DoorBox.ExpandBy(1000.f);
		SetActorTickEnabled(true);
	}
}

void ABlyskuchMeshCluster::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	// only Jack on foot opens doors (not the car, not the free camera)
	const bool bWalker = Pawn && Pawn->IsA<ACharacter>();
	const FVector L = Pawn ? Pawn->GetActorLocation() : FVector(1e9);
	const bool bNear = bWalker && DoorBox.IsInside(L);
	if (!bNear && !bAnyOpen) return;
	bAnyOpen = false;
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	for (FDoor& D : Doors)
	{
		float Target = 0.f;
		if (bNear && FVector::DistSquared(L, D.Center) < 210.f * 210.f)
		{
			// swing away from Jack: into the house when he comes from outside, out when he leaves
			if (FMath::IsNearlyZero(D.Angle)) D.Dir = FVector::DotProduct(L - D.Center, D.Inward) > 0.f ? 1.f : -1.f;
			Target = 92.f * D.Dir;
		}
		if (D.Angle != 0.f || Target != 0.f) bAnyOpen = true;
		if (FMath::IsNearlyEqual(D.Angle, Target, 0.01f)) continue;
		D.Angle = FMath::FInterpConstantTo(D.Angle, Target, Dt, 260.f);
		if (Comps.IsValidIndex(D.Comp) && Comps[D.Comp])
		{
			Comps[D.Comp]->UpdateInstanceTransform(D.Index, FTransform(FRotator(0.f, D.Angle, 0.f)) * D.Closed, true, true, false);
		}
	}
}

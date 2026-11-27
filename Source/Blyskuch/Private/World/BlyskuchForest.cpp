#include "World/BlyskuchForest.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogBlyskuchForest, Log, All);

ABlyskuchForest::ABlyskuchForest()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.2f;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Root->SetMobility(EComponentMobility::Static);
	RootComponent = Root;
}

void ABlyskuchForest::BeginPlay()
{
	Super::BeginPlay();
	if (!Load())
	{
		SetActorTickEnabled(false);
	}
}

bool ABlyskuchForest::Load()
{
	TArray<uint8> Data;
	const FString File = FPaths::ProjectContentDir() / TEXT("WorldData/Forest.bin");
	if (!FFileHelper::LoadFileToArray(Data, *File) || Data.Num() < 24 || FMemory::Memcmp(Data.GetData(), "BFOR", 4) != 0)
	{
		UE_LOG(LogBlyskuchForest, Warning, TEXT("no forest data (%s)"), *File);
		return false;
	}
	int64 P = 4;
	auto I32 = [&Data, &P]() { int32 V; FMemory::Memcpy(&V, Data.GetData() + P, 4); P += 4; return V; };
	auto F32 = [&Data, &P]() { float V; FMemory::Memcpy(&V, Data.GetData() + P, 4); P += 4; return V; };
	const int32 Version = I32();
	CellCm = F32() * 100.f;
	GridN = I32();
	OriginCm = F32() * 100.f;
	const int32 NumMeshes = I32();
	if (Version != 1 || GridN <= 0 || NumMeshes <= 0 || NumMeshes > 255) return false;
	for (int32 i = 0; i < NumMeshes; ++i)
	{
		uint16 Len;
		FMemory::Memcpy(&Len, Data.GetData() + P, 2);
		P += 2;
		const FUTF8ToTCHAR Conv(reinterpret_cast<const ANSICHAR*>(Data.GetData() + P), Len);
		MeshPaths.Add(FString(Conv.Length(), Conv.Get()));
		P += Len;
	}
	const int32 NC = GridN * GridN;
	CellFirst.SetNumUninitialized(NC);
	CellCount.SetNumUninitialized(NC);
	for (int32 c = 0; c < NC; ++c)
	{
		FMemory::Memcpy(&CellFirst[c], Data.GetData() + P, 4);
		FMemory::Memcpy(&CellCount[c], Data.GetData() + P + 4, 4);
		P += 8;
	}
	Records.Append(Data.GetData() + P, Data.Num() - P);
	Meshes.SetNumZeroed(NumMeshes);
	for (int32 i = 0; i < NumMeshes; ++i)
	{
		Meshes[i] = LoadObject<UStaticMesh>(nullptr, *MeshPaths[i]);
		if (Meshes[i]) MeshRefs.Add(Meshes[i]);
		else UE_LOG(LogBlyskuchForest, Warning, TEXT("missing tree mesh %s"), *MeshPaths[i]);
	}
	UE_LOG(LogBlyskuchForest, Display, TEXT("forest: %d trees, %d meshes, %dx%d cells of %.0f m"),
		NumTrees(), NumMeshes, GridN, GridN, CellCm / 100.f);
	return true;
}

FVector ABlyskuchForest::ViewLocation() const
{
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager) return PC->PlayerCameraManager->GetCameraLocation();
	}
	return FVector::ZeroVector;
}

int32 ABlyskuchForest::WantLevel(int32 Cx, int32 Cy, const FVector& View, bool& bCollide) const
{
	// distance from the view to the nearest point of the cell (2D); far views from the sky see a smaller near ring
	const double X0 = OriginCm + Cx * CellCm, Y0 = OriginCm + Cy * CellCm;
	const double Dx = FMath::Max3(X0 - View.X, 0.0, View.X - (X0 + CellCm));
	const double Dy = FMath::Max3(Y0 - View.Y, 0.0, View.Y - (Y0 + CellCm));
	const double D = FMath::Sqrt(Dx * Dx + Dy * Dy);
	bCollide = D < CollisionRadius;
	if (D < NearRadius) return 2;
	if (D < FarRadius) return 1;
	return 0;
}

void ABlyskuchForest::ClearCell(FCellState& S)
{
	for (UInstancedStaticMeshComponent* C : S.Comps)
	{
		if (C) C->DestroyComponent();
	}
	S.Comps.Reset();
	S.Level = 0;
	S.bCollide = false;
}

void ABlyskuchForest::BuildCell(int32 Cx, int32 Cy, int32 Level, bool bCollide)
{
	const int32 Key = Cy * GridN + Cx;
	FCellState& S = Active.FindOrAdd(Key);
	ClearCell(S);
	if (Level == 0)
	{
		Active.Remove(Key);
		return;
	}
	const uint32 First = CellFirst[Key], Count = CellCount[Key];
	const uint8 RankMax = Level == 2 ? 255 : static_cast<uint8>(FMath::Clamp(FarFraction * 255.f, 1.f, 255.f));
	const double X0 = OriginCm + Cx * CellCm, Y0 = OriginCm + Cy * CellCm;
	TArray<TArray<FTransform>> PerMesh;
	PerMesh.SetNum(Meshes.Num());
	for (uint32 k = 0; k < Count; ++k)
	{
		const uint8* R = Records.GetData() + int64(First + k) * RecordSize;
		if (R[9] > RankMax) continue;
		const int32 M = R[6];
		if (!Meshes.IsValidIndex(M) || !Meshes[M]) continue;
		uint16 Ux, Uy, Uz;
		FMemory::Memcpy(&Ux, R, 2);
		FMemory::Memcpy(&Uy, R + 2, 2);
		FMemory::Memcpy(&Uz, R + 4, 2);
		const FVector Loc(X0 + Ux / 65535.0 * CellCm, Y0 + Uy / 65535.0 * CellCm, (Uz / 10.0 - 100.0) * 100.0);
		float Scale = 0.5f + R[8] / 255.f;
		// the thinned ring stands for more trees: a little bigger so the canopy still reads from afar
		if (Level == 1) Scale *= 1.12f;
		PerMesh[M].Add(FTransform(FRotator(0.f, R[7] * (360.f / 256.f), 0.f), Loc - GetActorLocation(), FVector(Scale)));
	}
	for (int32 M = 0; M < PerMesh.Num(); ++M)
	{
		if (!PerMesh[M].Num()) continue;
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetStaticMesh(Meshes[M]);
		C->SetMobility(EComponentMobility::Static);
		C->SetCollisionEnabled(bCollide ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
		C->SetCanEverAffectNavigation(false);
		C->bWorldPositionOffsetWritesVelocity = false;
		C->SetupAttachment(Root);
		C->RegisterComponent();
		C->AddInstances(PerMesh[M], false, false, false);
		S.Comps.Add(C);
	}
	S.Level = Level;
	S.bCollide = bCollide;
}

void ABlyskuchForest::BuildAround(const FVector& Location)
{
	if (!GridN) return;
	const int32 R = FMath::CeilToInt(FarRadius / CellCm) + 1;
	const int32 Cx0 = FMath::FloorToInt((Location.X - OriginCm) / CellCm), Cy0 = FMath::FloorToInt((Location.Y - OriginCm) / CellCm);
	for (auto It = Active.CreateIterator(); It; ++It)
	{
		bool bC;
		const int32 Cx = It.Key() % GridN, Cy = It.Key() / GridN;
		if (WantLevel(Cx, Cy, Location, bC) == 0)
		{
			ClearCell(It.Value());
			It.RemoveCurrent();
		}
	}
	for (int32 Cy = FMath::Max(0, Cy0 - R); Cy <= FMath::Min(GridN - 1, Cy0 + R); ++Cy)
	{
		for (int32 Cx = FMath::Max(0, Cx0 - R); Cx <= FMath::Min(GridN - 1, Cx0 + R); ++Cx)
		{
			bool bC;
			const int32 L = WantLevel(Cx, Cy, Location, bC);
			const FCellState* S = Active.Find(Cy * GridN + Cx);
			if (L > 0 && (!S || S->Level != L || S->bCollide != bC)) BuildCell(Cx, Cy, L, bC);
		}
	}
}

void ABlyskuchForest::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!GridN) return;
	const FVector V = ViewLocation();
	// drop cells that fell out of range
	for (auto It = Active.CreateIterator(); It; ++It)
	{
		bool bC;
		const int32 Cx = It.Key() % GridN, Cy = It.Key() / GridN;
		if (WantLevel(Cx, Cy, V, bC) == 0)
		{
			ClearCell(It.Value());
			It.RemoveCurrent();
		}
	}
	// (re)build the few most urgent cells per tick, nearest first
	const int32 R = FMath::CeilToInt(FarRadius / CellCm) + 1;
	const int32 Cx0 = FMath::FloorToInt((V.X - OriginCm) / CellCm), Cy0 = FMath::FloorToInt((V.Y - OriginCm) / CellCm);
	TArray<TPair<double, FIntVector>> Want;
	for (int32 Cy = FMath::Max(0, Cy0 - R); Cy <= FMath::Min(GridN - 1, Cy0 + R); ++Cy)
	{
		for (int32 Cx = FMath::Max(0, Cx0 - R); Cx <= FMath::Min(GridN - 1, Cx0 + R); ++Cx)
		{
			bool bC;
			const int32 L = WantLevel(Cx, Cy, V, bC);
			if (L == 0 || CellCount[Cy * GridN + Cx] == 0) continue;
			const FCellState* S = Active.Find(Cy * GridN + Cx);
			if (S && S->Level == L && S->bCollide == bC) continue;
			const double D = FVector2D::Distance(FVector2D(OriginCm + (Cx + 0.5) * CellCm, OriginCm + (Cy + 0.5) * CellCm), FVector2D(V));
			Want.Add({ D, FIntVector(Cx, Cy, L | (bC ? 4 : 0)) });
		}
	}
	Want.Sort([](const TPair<double, FIntVector>& A, const TPair<double, FIntVector>& B) { return A.Key < B.Key; });
	for (int32 i = 0; i < FMath::Min(3, Want.Num()); ++i)
	{
		const FIntVector& W = Want[i].Value;
		BuildCell(W.X, W.Y, W.Z & 3, (W.Z & 4) != 0);
	}
}

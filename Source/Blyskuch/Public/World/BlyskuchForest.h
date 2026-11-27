// Forests and countryside trees of the 64 km island (Content/WorldData/Forest.bin from Tools/world/gen_forest.py).
// The map is split into 1 km cells; cells near the camera get every tree, a wider ring gets a thinned-out subset
// (by each tree's random rank), the rest of the island shows the forest ground texture only. Trees are the
// hand-made Nanite catalog trees, one instanced component per mesh per cell.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BlyskuchForest.generated.h"

class UInstancedStaticMeshComponent;
class UStaticMesh;

UCLASS()
class BLYSKUCH_API ABlyskuchForest : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchForest();

	/** Every tree of cells whose nearest point is closer than this (cm). */
	UPROPERTY(EditAnywhere, Category = "Forest")
	float NearRadius = 180000.f;

	/** Thinned trees out to this distance (cm). */
	UPROPERTY(EditAnywhere, Category = "Forest")
	float FarRadius = 650000.f;

	/** Fraction of the trees kept in the far ring. */
	UPROPERTY(EditAnywhere, Category = "Forest")
	float FarFraction = 0.3f;

	/** Trees closer than this (cm) to the camera get collision (cars hit them). */
	UPROPERTY(EditAnywhere, Category = "Forest")
	float CollisionRadius = 60000.f;

	/** Builds the cells around Location right now (screenshots, teleports). */
	void BuildAround(const FVector& Location);

	int32 NumTrees() const { return Records.Num() / RecordSize; }

protected:
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	static constexpr int32 RecordSize = 10;
	struct FCellState
	{
		int32 Level = 0;          // 0 none, 1 far (thinned), 2 near (all)
		bool bCollide = false;
		TArray<TObjectPtr<UInstancedStaticMeshComponent>> Comps;
	};

	bool Load();
	int32 WantLevel(int32 Cx, int32 Cy, const FVector& View, bool& bCollide) const;
	void BuildCell(int32 Cx, int32 Cy, int32 Level, bool bCollide);
	void ClearCell(FCellState& S);
	FVector ViewLocation() const;

	float CellCm = 102400.f;
	int32 GridN = 0;
	float OriginCm = 0.f;
	TArray<FString> MeshPaths;
	TArray<UStaticMesh*> Meshes;
	TArray<uint32> CellFirst;
	TArray<uint32> CellCount;
	TArray<uint8> Records;
	TMap<int32, FCellState> Active;

	UPROPERTY()
	TArray<TObjectPtr<UStaticMesh>> MeshRefs;

	UPROPERTY()
	TObjectPtr<USceneComponent> Root;
};

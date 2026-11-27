// Hand-made city buildings exported from Blender (Tools/city/export_ue.py -> ue_city_import.py).
// Content/WorldData/CityCatalog.json lists every building variant: its mesh parts (with instance transforms),
// the lot kinds it can stand on, its bounds and floors. ABlyskuchMeshCluster instances them per streaming cell.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BlyskuchCityMeshes.generated.h"

class UStaticMesh;
class UHierarchicalInstancedStaticMeshComponent;

struct FBlyskuchCityPart
{
	FString MeshPath;
	UStaticMesh* Mesh = nullptr;      // loaded on first use, rooted
	bool bGlass = false;
	TArray<FTransform> Xf;             // in building space (cm)
};

/** An exterior door: a separate leaf mesh that swings open when Jack comes near (Tools/city/kit.record_door). */
struct FBlyskuchCityDoor
{
	FString LeafPath;
	UStaticMesh* Leaf = nullptr;       // hinge at the origin, width along +X, outside +Y, bottom at Z 0
	FVector P0 = FVector::ZeroVector;  // building space (cm): hinge at the sill
	FVector P1 = FVector::ZeroVector;  // the other edge at the sill
	FVector Pn = FVector::ZeroVector;  // a point inside the house (1 m behind the hinge)
};

struct FBlyskuchCityVariant
{
	FString Name;
	TArray<FString> Kinds;
	FString Special;
	int32 Floors = 0;
	FBox Bounds = FBox(ForceInit);     // building space (cm); facade at X ~ 0 looking +X, body toward -X
	TArray<FBlyskuchCityPart> Parts;
	TArray<FBlyskuchCityDoor> Doors;
};

class BLYSKUCH_API FBlyskuchCityCatalog
{
public:
	static FBlyskuchCityCatalog& Get();

	bool IsValid() const { return Variants.Num() > 0; }

	/** Variant for a lot of the given kind / size (m) / floors, -1 if none. */
	int32 Pick(const FString& Kind, float LotW, float LotD, int32 Floors, int32 Seed) const;

	/** Tree variant (SM_Tree_<species>_<n>) for a species index, seed picks among them; -1 if none. */
	int32 PickTree(int32 Species, int32 Seed) const;

	/** Variant whose Special equals Name, -1 if none. */
	int32 FindSpecial(const FString& Name) const;

	const FBlyskuchCityVariant& Variant(int32 I) const { return Variants[I]; }

	/** Loads the meshes of a variant (synchronously, once). */
	void EnsureLoaded(int32 I);

private:
	FBlyskuchCityCatalog();
	TArray<FBlyskuchCityVariant> Variants;
	mutable TArray<TArray<int32>> TreeVariants;
};

/** All catalog buildings of one streaming cell (one hierarchical instanced component per mesh). */
UCLASS()
class BLYSKUCH_API ABlyskuchMeshCluster : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchMeshCluster();

	/** Queue one building (variant index) at a world transform; call Finish() afterwards. */
	void AddBuilding(int32 Variant, const FTransform& World);

	/** Creates the components and uploads the instances. */
	void Finish();

	virtual void Tick(float DeltaSeconds) override;

private:
	UPROPERTY()
	TArray<TObjectPtr<UHierarchicalInstancedStaticMeshComponent>> Comps;

	/** a door leaf: one instance of its leaf mesh; opens away from Jack while he is close */
	struct FDoor
	{
		UStaticMesh* Leaf = nullptr;
		int32 Comp = INDEX_NONE;
		int32 Index = INDEX_NONE;
		FTransform Closed;           // world
		FVector Center = FVector::ZeroVector;
		FVector Inward = FVector::ZeroVector;
		float Angle = 0.f;           // deg
		float Dir = -1.f;
	};
	TArray<FDoor> Doors;
	FBox DoorBox = FBox(ForceInit);
	bool bAnyOpen = false;

	TMap<UStaticMesh*, TArray<FTransform>> Pending;
	TSet<UStaticMesh*> Glass;
	TSet<UStaticMesh*> NoCollide;
};

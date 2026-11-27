// Modular City Sample buildings assembled on a lot: facade bands stacked to the wanted height,
// corner pieces, an entrance on the street side and a flat gravel roof.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BlyskuchBuildings.generated.h"

class UStaticMesh;
class UInstancedStaticMeshComponent;
class UMaterialInterface;

USTRUCT(BlueprintType)
struct FBlyskuchBuildingSpec
{
	GENERATED_BODY()

	/** Lot centre at ground level (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	FVector Center = FVector::ZeroVector;

	/** Direction the front (street) facade looks at, UE yaw in degrees. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	float Yaw = 0.f;

	/** Facade length along the street (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	float Width = 2000.f;

	/** Depth away from the street (cm). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	float Depth = 2000.f;

	/** Wanted height (cm); the real one snaps to whole facade bands. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	float Height = 3000.f;

	/** Lot kind from city.json (tower, office, hotel, condo, midrise, apartment, deco, warehouse). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	FString Kind = TEXT("midrise");

	/** Kit style (CHA, NYG, ...). Empty = picked from the kind and the seed. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	FString Style;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Building")
	int32 Seed = 0;
};

/** Window opening of a kit mesh in its own space (cm): Y0..Y1 along the facade, Z0..Z1, glass plane X. */
struct FBlyskuchOpening
{
	float Y0, Y1, Z0, Z1, GlassX;
};

/** One facade piece as placed by the assembler. */
struct FBlyskuchPlacedPiece
{
	UStaticMesh* Mesh = nullptr;
	FTransform Xf;                 // world
	FBox Box;                      // mesh-space bounds
	bool bCorner = false;
	int32 Band = 0;
	const TArray<FBlyskuchOpening>* Openings = nullptr;
};

/** Holds the instances of many buildings (one instanced component per kit mesh). */
UCLASS()
class BLYSKUCH_API ABlyskuchBuildingCluster : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchBuildingCluster();

	/** Assemble one building; returns the number of facade pieces placed (0 = failed). */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|City")
	int32 AddBuilding(const FBlyskuchBuildingSpec& Spec);

	/** Assemble many buildings with one instance upload per mesh; returns pieces placed. */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|City")
	int32 AddBuildings(const TArray<FBlyskuchBuildingSpec>& Specs);

	UFUNCTION(BlueprintCallable, Category = "Blyskuch|City")
	void ClearBuildings();

	UFUNCTION(BlueprintCallable, Category = "Blyskuch|City")
	static TArray<FString> GetStyleNames();

	/** Runs the deterministic facade layout of Spec; returns the real height (cm). */
	static float ForEachPiece(const FBlyskuchBuildingSpec& Spec, TFunctionRef<void(const FBlyskuchPlacedPiece&)> Fn, float* OutLastBandHeight = nullptr);

	/** Real height (cm) the spec will get once snapped to whole facade bands. */
	static float ResolveHeight(const FBlyskuchBuildingSpec& Spec);

	/** Heights (cm) of the facade bands from the ground up, and how many of them are roof / cornice bands. */
	static void ResolveBands(const FBlyskuchBuildingSpec& Spec, TArray<float>& OutHeights, int32& OutTopBands);

	/** Height (cm) of the last building added, after snapping to bands. */
	UFUNCTION(BlueprintCallable, Category = "Blyskuch|City")
	float GetLastHeight() const { return LastHeight; }

private:
	UPROPERTY()
	TObjectPtr<USceneComponent> Root;

	UPROPERTY()
	TMap<TObjectPtr<UStaticMesh>, TObjectPtr<UInstancedStaticMeshComponent>> Pools;

	UPROPERTY()
	TObjectPtr<UInstancedStaticMeshComponent> Roofs;

	float LastHeight = 0.f;

	/** Transforms waiting to be uploaded (relative to the actor), per mesh; nullptr key = roof slabs. */
	TMap<UStaticMesh*, TArray<FTransform>> Pending;

	int32 Assemble(const FBlyskuchBuildingSpec& Spec);
	void AddPiece(UStaticMesh* Mesh, const FTransform& T);
	void AddRoof(const FTransform& T);
	void Flush();
	UInstancedStaticMeshComponent* PoolFor(UStaticMesh* Mesh, UMaterialInterface* Mat);
};

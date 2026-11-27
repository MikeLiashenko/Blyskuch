// Streams the city of the 64 km world around the camera: every lot of Content/WorldData/Lots.bin
// gets a cheap box for the skyline, and lots near the camera get full City Sample facades.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "City/BlyskuchBuildings.h"
#include "BlyskuchCity.generated.h"

class ABlyskuchBuildingCluster;
class UInstancedStaticMeshComponent;

UCLASS()
class BLYSKUCH_API ABlyskuchCity : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchCity();

	/** Full facades are built for cells whose centre is closer than this (cm). */
	UPROPERTY(EditAnywhere, Category = "City")
	float DetailRadius = 140000.f;

	/** Interiors are generated for buildings closer than this (cm) and removed past 1.6x. */
	UPROPERTY(EditAnywhere, Category = "City")
	float InteriorRadius = 12000.f;

	/** Cell size (cm) of the streaming grid. */
	UPROPERTY(EditAnywhere, Category = "City")
	float CellSize = 51200.f;

	/** Builds everything near Location right now (used before screenshots / after teleports). */
	void BuildAround(const FVector& Location);

	int32 NumLots() const { return Lots.Num(); }

	/** Building spec of the lot nearest to P (false if none within 200 m). */
	bool FindNearestSpec(const FVector& P, FBlyskuchBuildingSpec& Out) const;

	/**
	 * Jack's home (the "hero" lot in Pine Cove, Tools/city/hero.py): converts a point in the house builder frame
	 * (metres: x along the facade, y back from the street, z up) to the world. False if the world has no home.
	 */
	bool HomePoint(const FVector& BuilderM, FVector& OutWorld) const;
	/** world yaw of the builder's +y axis (from the street into the lot) */
	float HomeInwardYaw() const { return HomeXf.GetRotation().Rotator().Yaw + 180.f; }

protected:
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

private:
	struct FLot
	{
		FBlyskuchBuildingSpec Spec;
		float RealHeight = 0.f;
		int32 Variant = -1;          // hand-made catalog building (-1 = old City Sample kit)
		FTransform Xf;               // world transform of the catalog building
		bool bTree = false;          // town tree (no proxy, not a building)
	};
	struct FCell
	{
		TArray<int32> Lots;
		TObjectPtr<UInstancedStaticMeshComponent> Proxy;
		TWeakObjectPtr<AActor> Full;
		TWeakObjectPtr<AActor> Mesh;
	};

	TArray<FLot> Lots;
	FTransform HomeXf;
	bool bHasHome = false;
	TMap<int32, TWeakObjectPtr<class ABlyskuchInterior>> Interiors;
	void UpdateInteriors(const FVector& View, int32 MaxNew);
	TMap<FIntPoint, FCell> Cells;

	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> ProxyComponents;

	UPROPERTY()
	TObjectPtr<USceneComponent> Root;

	void LoadLots();
	void BuildProxies();
	FIntPoint CellOf(const FVector& P) const;
	FVector CellCenter(const FIntPoint& C) const;
	void SetFull(const FIntPoint& Key, FCell& Cell, bool bFull);
	FVector ViewLocation() const;
};

// Walkable interior of one City Sample building: floor slabs on every facade band, a stair / lift core,
// corridors with rooms behind door openings, and a shop or lobby on the ground floor.
// Built on demand by ABlyskuchCity for buildings close to the camera.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "City/BlyskuchBuildings.h"
#include "BlyskuchInterior.generated.h"

class UInstancedStaticMeshComponent;
class UMaterialInterface;

UCLASS()
class BLYSKUCH_API ABlyskuchInterior : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchInterior();

	/** Generates the interior for the building (actor transform is set from the spec). */
	void Build(const FBlyskuchBuildingSpec& Spec);

	/** Switches the real lights to the storey the viewer is on (none when outside). */
	void UpdateLights(const FVector& ViewWorld);

	/** Number of storeys generated. */
	int32 NumFloors() const { return Floors; }

private:
	UPROPERTY()
	TObjectPtr<USceneComponent> Root;

	UPROPERTY()
	TMap<TObjectPtr<UMaterialInterface>, TObjectPtr<UInstancedStaticMeshComponent>> Pools;

	TMap<UMaterialInterface*, TArray<FTransform>> Pending;
	int32 Floors = 0;
	TArray<FVector4f> Lamps;      // building space xyz + storey index
	TArray<FVector2f> StoreyZ;
	FBox2f Footprint = FBox2f(ForceInit);
	int32 LitStorey = -2;

	UPROPERTY()
	TArray<TObjectPtr<class UPointLightComponent>> Lights;
	FTransform BuildingToActor;

	/** Axis-aligned box in building space (cm): X = towards the street, Y = along the facade. */
	void Box(const FVector& Min, const FVector& Max, UMaterialInterface* Mat);
	/** Horizontal slab with an optional rectangular hole (Hole.IsValid). */
	void Slab(const FBox2D& Area, const FBox2D& Hole, float ZTop, float Thick, UMaterialInterface* Top);
	/** Wall running along Y at X = X0..X1 from Y0 to Y1 with door openings centred at the given Y values. */
	void WallY(float X0, float X1, float Y0, float Y1, float Z0, float Z1, const TArray<float>& Doors, float DoorW, UMaterialInterface* Mat);
	/** Wall running along X at Y = Y0..Y1 from X0 to X1 with door openings centred at the given X values. */
	void WallX(float Y0, float Y1, float X0, float X1, float Z0, float Z1, const TArray<float>& Doors, float DoorW, UMaterialInterface* Mat);
	void Flush();
};

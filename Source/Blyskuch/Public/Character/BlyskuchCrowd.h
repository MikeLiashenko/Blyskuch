#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "BlyskuchCrowd.generated.h"

class USkeletalMeshComponent;
class UBlyskuchAnimInstance;

/** One pedestrian: a skinned Rocketbox avatar walking the town sidewalks along the road graph. */
UCLASS(NotPlaceable)
class BLYSKUCH_API ABlyskuchPedestrian : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchPedestrian();

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USkeletalMeshComponent> Mesh;

	// sidewalk walking: from node A to node B on side Side (+1 right of A->B, -1 left)
	int32 A = INDEX_NONE;
	int32 B = INDEX_NONE;
	float T = 0.f;
	float Side = 1.f;
	float Speed = 120.f;        // cm/s while walking
	float Pause = 0.f;          // > 0: standing (phone, looking around)
	float Dodge = 0.f;          // > 0: running out of the way of a car
	FVector DodgeDir = FVector::ZeroVector;
	FVector Pos = FVector::ZeroVector;   // smoothed position
	float GroundZ = 0.f;
	float NextTrace = 0.f;
	float CurYaw = 0.f;
	bool bFemale = false;
	float CurSpeed = 0.f;
	float Reflex = 1.f;         // < 0.35: too slow to jump out of the way of a car
	bool bDown = false;         // knocked down by the car (ragdoll)
	float DownTime = 0.f;
};

/**
 * Keeps up to MaxPedestrians people on the town sidewalks around the player: spawned 30..140 m away, removed beyond
 * 190 m. They walk, stop to look at their phones, turn at junctions and jump out of the way of fast cars.
 */
UCLASS(NotPlaceable)
class BLYSKUCH_API ABlyskuchCrowd : public AActor
{
	GENERATED_BODY()

public:
	ABlyskuchCrowd();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	int32 MaxPedestrians = 56;
	/** spawn everyone for the current view right away (after a teleport / for shots); Radius limits how far (cm) */
	void Refill(float Radius = 0.f);
	/** shots: the car's way of knocking down the pedestrian nearest to Where, as if hit at Speed (cm/s) from the car;
	 *  returns false when nobody is near (OutAt = where they stood) */
	bool DebugKnockNearest(class ABlyskuchCar* Car, const FVector& Where, float Speed, FVector& OutAt);
	/** shots: where the body of the last pedestrian knocked down by DebugKnockNearest is now (false: none) */
	bool DebugLastBody(FVector& OutAt) const;

private:
	bool SpawnOne(const FVector& Center, float MinDist, float MaxDist);
	void StepPedestrian(ABlyskuchPedestrian* P, float Dt, const FVector& Player, const FVector& CarPos, const FVector& CarVel);
	void KnockDown(ABlyskuchPedestrian* P, class ABlyskuchCar* Car, const FVector& CarVel, const FVector& Local);
	FVector SidewalkPoint(int32 A, int32 B, float T, float Side) const;

	UPROPERTY(Transient)
	TArray<TObjectPtr<ABlyskuchPedestrian>> People;
	UPROPERTY(Transient)
	TArray<TObjectPtr<class USkeletalMesh>> Meshes;
	TArray<bool> MeshFemale;
	TArray<FString> MeshNames;
	float SpawnClock = 0.f;
	TWeakObjectPtr<ABlyskuchPedestrian> LastKnocked;
	FRandomStream Rng;
};

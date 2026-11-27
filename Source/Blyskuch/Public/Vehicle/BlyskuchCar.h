#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "BlyskuchCar.generated.h"

class UBoxComponent;
class UStaticMeshComponent;
class USkeletalMeshComponent;
class USpringArmComponent;
class UCameraComponent;
class USpotLightComponent;
class UAudioComponent;
class UMaterialInstanceDynamic;
class UProceduralMeshComponent;
class USoundBase;

/**
 * Jack's storm chaser: arcade driving on the island roads. Kinematic: four wheel traces give the ride height, pitch
 * and roll, a box sweep stops the car at walls and buildings, tyre grip bleeds the sideways speed (handbrake = drift)
 * and limits how fast the car can turn at speed. Crashes dent the body (its mesh is copied into a procedural mesh and
 * pushed in round the impact), break the glass and the headlights and wear the car down until it is wrecked.
 * W/S or the triggers drive and brake/reverse, A/D or the left stick steer, Space is the handbrake, the mouse orbits
 * the chase camera (it swings back behind the car on its own).
 */
UCLASS()
class BLYSKUCH_API ABlyskuchCar : public APawn
{
	GENERATED_BODY()

public:
	ABlyskuchCar();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	void SetDriver(bool bOccupied);
	bool HasDriver() const { return bDriver; }
	void SetInputEnabled(bool bEnabled) { bInputEnabled = bEnabled; }
	/** put the car on the ground at Location facing Yaw (stops it) */
	void PlaceAt(const FVector& Location, float Yaw);

	/** forward speed, cm/s (negative when reversing) */
	float GetForwardSpeed() const { return ForwardSpeed; }
	/** full horizontal velocity (forward + sideways slip), cm/s */
	FVector GetCarVelocity() const;
	/** a pedestrian went under the car (BlyskuchCrowd): small dent at the front, a thud */
	void OnHitPedestrian(const FVector& LocalPoint, float Speed);
	/** 0 = new .. 1 = wrecked (does not drive any more) */
	float GetDamage() const { return Damage; }
	bool IsWrecked() const { return Damage >= 1.f; }
	/** shots: a hit at a point (actor space, cm) pushing in along LocalInward with Speed (cm/s) */
	void DebugHit(const FVector& LocalPoint, const FVector& LocalInward, float Speed)
	{
		CrashCooldown = 0.f;
		Crash(GetActorTransform().TransformPosition(LocalPoint), GetActorTransform().TransformVectorNoScale(LocalInward), Speed);
	}
	/** fix everything (teleports to a place, new game) */
	void Repair();
	FVector GetDriverDoor() const;
	/** where Jack stands after getting out */
	FVector GetExitPoint() const;

	/** autopilot for demos and shots: steer along these points (cm) at the given speed */
	void SetAutopilot(const TArray<FVector>& Points, float Speed);
	/** keep the chase camera where it is for a while (shots) */
	void SetCameraHold(float Seconds) { LookIdle = -Seconds; }

	static constexpr float RideHeight = 95.f;   // box centre above the ground

private:
	void ReadInput(float Dt, float& Throttle, float& Brake, float& Steer, bool& bHandbrake);
	void Autopilot(float& Throttle, float& Brake, float& Steer);
	void UpdateCamera(float Dt, float MouseX, float MouseY, bool bLooked);
	/** something hard hit the car at a world point, pushing in along -Normal with Speed (cm/s) into it */
	void Crash(const FVector& WorldPoint, const FVector& Normal, float Speed);
	void BuildShell();
	void Dent(const FVector& LocalPoint, const FVector& LocalPush, float Depth, float Radius);
	void PlayOneShot(USoundBase* Sound, float Volume, float Pitch);

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UBoxComponent> Box;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> Body;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> Wheels[4];
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USkeletalMeshComponent> Driver;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpringArmComponent> Arm;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> Camera;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpotLightComponent> Headlights[2];
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UAudioComponent> Engine;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> TailMID;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> HeadMID;

	bool bDriver = false;
	bool bInputEnabled = true;
	float ForwardSpeed = 0.f;
	FVector2D Lateral = FVector2D::ZeroVector;   // sideways velocity, cm/s
	float VerticalSpeed = 0.f;
	float Yaw = 0.f;
	float SteerAngle = 0.f;   // deg
	float WheelSpin = 0.f;    // rad
	float WheelZ[4] = { 0, 0, 0, 0 };
	float LookIdle = 10.f;
	float HoldTime = 0.f;
	float Rpm = 0.f;
	bool bBraking = false;
	float LeanPitch = 0.f;
	float LeanRoll = 0.f;

	TArray<FVector> AutoPoints;
	float AutoSpeed = 0.f;
	int32 AutoIndex = 0;

	// ---- damage
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UProceduralMeshComponent> Shell;     // the deformable copy of Body
	struct FShellSection
	{
		TArray<FVector> Base;        // undamaged positions (body space, cm)
		TArray<FVector> Pos;
		TArray<FVector> Normals;
		TArray<int32> Tris;
		TArray<FVector2D> UV;
		TArray<FLinearColor> Colors;
		bool bDirty = false;
	};
	TArray<FShellSection> Sections;
	int32 GlassSection = INDEX_NONE;
	float Damage = 0.f;
	bool bGlassBroken = false;
	bool bLightsBroken = false;
	float CrashCooldown = 0.f;
	float Shake = 0.f;
	UPROPERTY(Transient)
	TObjectPtr<USoundBase> CrashSound;
	UPROPERTY(Transient)
	TObjectPtr<USoundBase> GlassSound;
	UPROPERTY(Transient)
	TObjectPtr<USoundBase> ThudSound;
};

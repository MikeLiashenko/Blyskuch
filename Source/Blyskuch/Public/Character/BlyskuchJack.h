#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "BlyskuchJack.generated.h"

class USpringArmComponent;
class UCameraComponent;
class UBlyskuchAnimInstance;

/**
 * Jack, the storm chaser: third person on foot. W/S/A/D (left stick) move relative to the camera, Shift sprints,
 * Alt walks, the mouse (right stick) orbits the camera. Input is polled from the controller like the fly camera.
 */
UCLASS()
class BLYSKUCH_API ABlyskuchJack : public ACharacter
{
	GENERATED_BODY()

public:
	ABlyskuchJack(const FObjectInitializer& ObjectInitializer);

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;

	void SetInputEnabled(bool bEnabled) { bInputEnabled = bEnabled; }
	/** place on the ground at Location (cm), facing Yaw; waits for the ground to stream in */
	void PlaceAt(const FVector& Location, float Yaw);
	float GetGroundSpeed() const;

	UPROPERTY(EditAnywhere, Category = "Jack")
	float JogSpeed = 300.f;
	UPROPERTY(EditAnywhere, Category = "Jack")
	float SprintSpeed = 460.f;
	UPROPERTY(EditAnywhere, Category = "Jack")
	float WalkSpeed = 150.f;

private:
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USpringArmComponent> Arm;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> Camera;

	bool bInputEnabled = true;
	float HoldTime = 0.f;     // waiting for ground collision after a teleport
	float IdleLook = 0.f;
};

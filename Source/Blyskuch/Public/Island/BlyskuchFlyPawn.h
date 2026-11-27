#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "BlyskuchFlyPawn.generated.h"

class USphereComponent;
class UCameraComponent;

/**
 * Free camera for looking around the island: smooth acceleration, terrain/building collision,
 * keyboard + mouse and gamepad. Input is polled from the owning player controller.
 */
UCLASS()
class BLYSKUCH_API ABlyskuchFlyPawn : public APawn
{
	GENERATED_BODY()

public:
	ABlyskuchFlyPawn();

	virtual void Tick(float DeltaSeconds) override;

	/** Instantly move the camera (teleport); kills velocity. */
	void TeleportCamera(const FVector& Location, const FRotator& Rotation);

	float GetBaseSpeed() const { return BaseSpeed; }
	float GetCurrentSpeed() const { return Velocity.Size(); }
	void SetInputEnabled(bool bEnabled) { bInputEnabled = bEnabled; }

	/** Camera speed in cm/s chosen with the mouse wheel / bumpers. */
	UPROPERTY(EditAnywhere, Category = "Fly")
	float BaseSpeed = 6000.f;

private:
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<USphereComponent> Collision;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> Camera;

	FVector Velocity = FVector::ZeroVector;
	bool bInputEnabled = true;
};

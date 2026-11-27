#include "Island/BlyskuchFlyPawn.h"

#include "Camera/CameraComponent.h"
#include "Components/SphereComponent.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"

ABlyskuchFlyPawn::ABlyskuchFlyPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = false;

	Collision = CreateDefaultSubobject<USphereComponent>(TEXT("Collision"));
	Collision->InitSphereRadius(60.f);
	Collision->SetCollisionProfileName(TEXT("Pawn"));
	Collision->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	RootComponent = Collision;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Collision);
	Camera->SetFieldOfView(80.f);
	Camera->bUsePawnControlRotation = true;

	bUseControllerRotationYaw = false;
	bUseControllerRotationPitch = false;
	AutoPossessPlayer = EAutoReceiveInput::Disabled;
}

void ABlyskuchFlyPawn::TeleportCamera(const FVector& Location, const FRotator& Rotation)
{
	SetActorLocation(Location, false, nullptr, ETeleportType::TeleportPhysics);
	Velocity = FVector::ZeroVector;
	if (AController* C = GetController())
	{
		C->SetControlRotation(Rotation);
	}
}

void ABlyskuchFlyPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC)
	{
		return;
	}
	const float Dt = FMath::Min(DeltaSeconds, 0.05f);

	FVector Wish = FVector::ZeroVector;
	float Boost = 1.f;
	if (bInputEnabled)
	{
		// Look: mouse + right stick.
		float MX = 0.f, MY = 0.f;
		PC->GetInputMouseDelta(MX, MY);
		const float RX = PC->GetInputAnalogKeyState(EKeys::Gamepad_RightX);
		const float RY = PC->GetInputAnalogKeyState(EKeys::Gamepad_RightY);
		FRotator Rot = PC->GetControlRotation();
		Rot.Yaw += MX * 0.45f + RX * 110.f * Dt;
		Rot.Pitch = FMath::ClampAngle(FRotator::NormalizeAxis(Rot.Pitch + MY * 0.45f + RY * 80.f * Dt), -89.f, 89.f);
		Rot.Roll = 0.f;
		PC->SetControlRotation(Rot);

		auto Key = [PC](const FKey& K) { return PC->IsInputKeyDown(K) ? 1.f : 0.f; };
		const float Fwd = Key(EKeys::W) - Key(EKeys::S) + Key(EKeys::Up) - Key(EKeys::Down) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftY);
		const float Right = Key(EKeys::D) - Key(EKeys::A) + Key(EKeys::Right) - Key(EKeys::Left) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftX);
		const float Up = Key(EKeys::E) + Key(EKeys::SpaceBar) - Key(EKeys::Q) - Key(EKeys::C)
			+ PC->GetInputAnalogKeyState(EKeys::Gamepad_RightTriggerAxis) - PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftTriggerAxis);

		const FRotationMatrix M(Rot);
		Wish = M.GetUnitAxis(EAxis::X) * Fwd + M.GetUnitAxis(EAxis::Y) * Right + FVector::UpVector * Up;
		if (Wish.SizeSquared() > 1.f)
		{
			Wish.Normalize();
		}
		if (PC->IsInputKeyDown(EKeys::LeftShift) || PC->IsInputKeyDown(EKeys::Gamepad_LeftThumbstick))
		{
			Boost = 4.f;
		}
		if (PC->IsInputKeyDown(EKeys::LeftAlt))
		{
			Boost = 0.2f;
		}
		if (PC->WasInputKeyJustPressed(EKeys::MouseScrollUp) || PC->WasInputKeyJustPressed(EKeys::Gamepad_RightShoulder))
		{
			BaseSpeed = FMath::Clamp(BaseSpeed * 1.35f, 500.f, 150000.f);
		}
		if (PC->WasInputKeyJustPressed(EKeys::MouseScrollDown) || PC->WasInputKeyJustPressed(EKeys::Gamepad_LeftShoulder))
		{
			BaseSpeed = FMath::Clamp(BaseSpeed / 1.35f, 500.f, 150000.f);
		}
	}

	// Smooth acceleration towards the wished velocity; slow down faster near the ground.
	const FVector Target = Wish * BaseSpeed * Boost;
	Velocity = FMath::VInterpTo(Velocity, Target, Dt, Wish.IsNearlyZero() ? 5.f : 3.2f);

	FVector Delta = Velocity * Dt;
	if (!Delta.IsNearlyZero())
	{
		FHitResult Hit;
		AddActorWorldOffset(Delta, true, &Hit);
		if (Hit.bBlockingHit)
		{
			// Slide along whatever we hit.
			const FVector Remaining = FVector::VectorPlaneProject(Delta * (1.f - Hit.Time), Hit.Normal);
			Velocity = FVector::VectorPlaneProject(Velocity, Hit.Normal);
			AddActorWorldOffset(Remaining + Hit.Normal * 2.f, true);
		}
	}

	// Stay above the sea and inside the playable area.
	FVector L = GetActorLocation();
	L.X = FMath::Clamp(L.X, -4500000.0, 4500000.0);   // 64 km world + 13 km of open sea around it
	L.Y = FMath::Clamp(L.Y, -4500000.0, 4500000.0);
	L.Z = FMath::Clamp(L.Z, 120.0, 900000.0);
	if (!L.Equals(GetActorLocation()))
	{
		SetActorLocation(L);
	}
}

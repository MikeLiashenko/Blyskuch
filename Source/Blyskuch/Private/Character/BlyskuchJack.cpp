#include "Character/BlyskuchJack.h"

#include "Character/BlyskuchAnimInstance.h"
#include "Character/BlyskuchCharacterData.h"

#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputCoreTypes.h"

ABlyskuchJack::ABlyskuchJack(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	PrimaryActorTick.bCanEverTick = true;
	GetCapsuleComponent()->InitCapsuleSize(32.f, 90.f);

	USkeletalMeshComponent* M = GetMesh();
	M->SetRelativeLocationAndRotation(FVector(0, 0, -90.f), FRotator(0, -90.f, 0));
	M->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
	M->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPose;
	M->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	bUseControllerRotationYaw = false;
	bUseControllerRotationPitch = false;
	bUseControllerRotationRoll = false;
	UCharacterMovementComponent* CM = GetCharacterMovement();
	CM->bOrientRotationToMovement = true;
	CM->RotationRate = FRotator(0, 620.f, 0);
	CM->MaxWalkSpeed = JogSpeed;
	CM->MaxAcceleration = 1400.f;
	CM->BrakingDecelerationWalking = 1600.f;
	CM->GroundFriction = 9.f;
	CM->MaxStepHeight = 50.f;
	CM->SetWalkableFloorAngle(50.f);
	CM->bCanWalkOffLedges = true;

	Arm = CreateDefaultSubobject<USpringArmComponent>(TEXT("Arm"));
	Arm->SetupAttachment(GetCapsuleComponent());
	Arm->TargetArmLength = 330.f;
	Arm->TargetOffset = FVector(0, 0, 62.f);
	Arm->SocketOffset = FVector(0, 38.f, 0.f);
	Arm->bUsePawnControlRotation = true;
	Arm->bEnableCameraLag = true;
	Arm->CameraLagSpeed = 14.f;
	Arm->ProbeSize = 14.f;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Arm, USpringArmComponent::SocketName);
	Camera->SetFieldOfView(72.f);
	Camera->bUsePawnControlRotation = false;
	AutoPossessPlayer = EAutoReceiveInput::Disabled;
}

void ABlyskuchJack::BeginPlay()
{
	Super::BeginPlay();
	if (USkeletalMesh* SK = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Characters/Jack/SK_Jack.SK_Jack")))
	{
		GetMesh()->SetSkeletalMesh(SK);
	}
	GetMesh()->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
	if (UBlyskuchAnimInstance* A = Cast<UBlyskuchAnimInstance>(GetMesh()->GetAnimInstance()))
	{
		A->SetAnimSet(FBlyskuchCharacterData::Get().MakeSet(false, TEXT("m_walk_fast_01"), TEXT("m_idle_breathe_01")));
	}
}

float ABlyskuchJack::GetGroundSpeed() const
{
	return GetVelocity().Size2D();
}

void ABlyskuchJack::PlaceAt(const FVector& Location, float Yaw)
{
	SetActorLocationAndRotation(Location + FVector(0, 0, 100.f), FRotator(0, Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
	GetCharacterMovement()->StopMovementImmediately();
	// hold in place until the floor below is there (streaming after a fast travel)
	GetCharacterMovement()->SetMovementMode(MOVE_None);
	HoldTime = 0.01f;
	if (AController* C = GetController())
	{
		C->SetControlRotation(FRotator(-12.f, Yaw, 0));
	}
}

void ABlyskuchJack::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Dt = FMath::Min(DeltaSeconds, 0.05f);

	if (HoldTime > 0.f)
	{
		HoldTime += Dt;
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(JackGround), false, this);
		const FVector L = GetActorLocation();
		// the floor right under the feet first (under a porch roof / inside a house), from 5 m up only when the place was
		// below the ground that streamed in
		if (GetWorld()->LineTraceSingleByChannel(Hit, L + FVector(0, 0, 40), L - FVector(0, 0, 3000), ECC_Visibility, Q)
			|| GetWorld()->LineTraceSingleByChannel(Hit, L + FVector(0, 0, 500), L - FVector(0, 0, 3000), ECC_Visibility, Q) || HoldTime > 8.f)
		{
			if (Hit.bBlockingHit)
			{
				SetActorLocation(Hit.ImpactPoint + FVector(0, 0, 92.f), false, nullptr, ETeleportType::TeleportPhysics);
			}
			GetCharacterMovement()->SetMovementMode(MOVE_Walking);
			HoldTime = 0.f;
		}
	}

	if (UBlyskuchAnimInstance* A = Cast<UBlyskuchAnimInstance>(GetMesh()->GetAnimInstance()))
	{
		A->Speed = GetGroundSpeed();
		A->bSeated = false;
	}

	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC || !bInputEnabled)
	{
		return;
	}
	float MX = 0.f, MY = 0.f;
	PC->GetInputMouseDelta(MX, MY);
	const float RX = PC->GetInputAnalogKeyState(EKeys::Gamepad_RightX);
	const float RY = PC->GetInputAnalogKeyState(EKeys::Gamepad_RightY);
	FRotator Rot = PC->GetControlRotation();
	Rot.Yaw += MX * 0.45f + RX * 120.f * Dt;
	Rot.Pitch = FMath::ClampAngle(FRotator::NormalizeAxis(Rot.Pitch + MY * 0.45f + RY * 80.f * Dt), -70.f, 40.f);
	Rot.Roll = 0.f;
	PC->SetControlRotation(Rot);

	auto Key = [PC](const FKey& K) { return PC->IsInputKeyDown(K) ? 1.f : 0.f; };
	const float Fwd = Key(EKeys::W) - Key(EKeys::S) + Key(EKeys::Up) - Key(EKeys::Down) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftY);
	const float Right = Key(EKeys::D) - Key(EKeys::A) + Key(EKeys::Right) - Key(EKeys::Left) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftX);
	FVector Wish = FRotator(0, Rot.Yaw, 0).RotateVector(FVector(Fwd, Right, 0));
	const float Mag = FMath::Min(Wish.Size(), 1.f);
	const bool bSprint = PC->IsInputKeyDown(EKeys::LeftShift) || PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Bottom);
	const bool bWalk = PC->IsInputKeyDown(EKeys::LeftAlt) || PC->IsInputKeyDown(EKeys::LeftControl);
	GetCharacterMovement()->MaxWalkSpeed = bWalk ? WalkSpeed : bSprint ? SprintSpeed : JogSpeed;
	if (Mag > 0.05f)
	{
		AddMovementInput(Wish.GetSafeNormal(), Mag);
	}
}

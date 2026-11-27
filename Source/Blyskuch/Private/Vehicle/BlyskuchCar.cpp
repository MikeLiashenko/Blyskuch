#include "Vehicle/BlyskuchCar.h"

#include "Character/BlyskuchAnimInstance.h"
#include "Character/BlyskuchCharacterData.h"
#include "Weather/BlyskuchWeather.h"

#include "Camera/CameraComponent.h"
#include "Components/AudioComponent.h"
#include "Components/BoxComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputCoreTypes.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "ProceduralMeshComponent.h"
#include "Rendering/StaticMeshVertexBuffer.h"
#include "Rendering/PositionVertexBuffer.h"
#include "Rendering/ColorVertexBuffer.h"
#include "StaticMeshResources.h"
#include "Sound/SoundBase.h"

namespace
{
	// wheel centres relative to the ground point under the car (UE: x forward, y right)
	const FVector WheelPos[4] = { FVector(143, -83, 40), FVector(143, 83, 40), FVector(-143, -83, 40), FVector(-143, 83, 40) };
	constexpr float WheelRadius = 41.f;
	constexpr float Wheelbase = 286.f;
	constexpr float Track = 166.f;
	constexpr float MaxSpeed = 5000.f;      // 180 km/h
	constexpr float MaxReverse = 1100.f;
}

ABlyskuchCar::ABlyskuchCar()
{
	PrimaryActorTick.bCanEverTick = true;

	Box = CreateDefaultSubobject<UBoxComponent>(TEXT("Box"));
	Box->InitBoxExtent(FVector(232.f, 96.f, 48.f));
	Box->SetCollisionProfileName(TEXT("Vehicle"));
	Box->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
	Box->SetCollisionResponseToChannel(ECC_Camera, ECR_Ignore);
	RootComponent = Box;

	Body = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(Box);
	Body->SetRelativeLocation(FVector(0, 0, -RideHeight));
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Shell = CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("Shell"));
	Shell->SetupAttachment(Body);
	Shell->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Shell->bUseAsyncCooking = false;
	Shell->SetVisibility(false);
	for (int32 i = 0; i < 4; ++i)
	{
		Wheels[i] = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("Wheel%d"), i));
		Wheels[i]->SetupAttachment(Box);
		Wheels[i]->SetRelativeLocation(WheelPos[i] - FVector(0, 0, RideHeight));
		Wheels[i]->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	}
	Driver = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Driver"));
	Driver->SetupAttachment(Box);
	// sit animation: pelvis 59 cm above the feet; seat cushion top 104 cm above the ground, floor at 60 cm
	Driver->SetRelativeLocationAndRotation(FVector(-14.f, -42.f, 55.f - RideHeight), FRotator(0, -90.f, 0));
	Driver->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Driver->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
	Driver->SetVisibility(false);

	for (int32 s = 0; s < 2; ++s)
	{
		USpotLightComponent* L = CreateDefaultSubobject<USpotLightComponent>(s ? TEXT("HeadlightR") : TEXT("HeadlightL"));
		L->SetupAttachment(Box);
		L->SetRelativeLocationAndRotation(FVector(240.f, s ? 68.f : -68.f, 82.f - RideHeight), FRotator(-6.f, 0, 0));
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetIntensity(9000.f);
		L->SetAttenuationRadius(6500.f);
		L->SetInnerConeAngle(16.f);
		L->SetOuterConeAngle(34.f);
		L->SetLightColor(FLinearColor(1.f, 0.93f, 0.82f));
		L->SetCastShadows(s == 0);
		L->SetVisibility(false);
		Headlights[s] = L;
	}

	Arm = CreateDefaultSubobject<USpringArmComponent>(TEXT("Arm"));
	Arm->SetupAttachment(Box);
	Arm->TargetArmLength = 720.f;
	Arm->TargetOffset = FVector(0, 0, 150.f);
	Arm->bUsePawnControlRotation = true;
	Arm->bInheritPitch = false;
	Arm->bInheritRoll = false;
	Arm->bEnableCameraLag = true;
	Arm->CameraLagSpeed = 9.f;
	Arm->CameraLagMaxDistance = 300.f;
	Arm->ProbeSize = 18.f;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Arm, USpringArmComponent::SocketName);
	Camera->SetFieldOfView(76.f);

	Engine = CreateDefaultSubobject<UAudioComponent>(TEXT("Engine"));
	Engine->SetupAttachment(Box);
	Engine->bAutoActivate = false;

	bUseControllerRotationYaw = false;
	bUseControllerRotationPitch = false;
	AutoPossessPlayer = EAutoReceiveInput::Disabled;
}

void ABlyskuchCar::BeginPlay()
{
	Super::BeginPlay();
	Body->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Vehicles/Chaser/SM_Chaser_Body.SM_Chaser_Body")));
	UStaticMesh* WheelMesh = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Vehicles/Chaser/SM_Chaser_Wheel.SM_Chaser_Wheel"));
	for (UStaticMeshComponent* W : Wheels)
	{
		W->SetStaticMesh(WheelMesh);
	}
	const int32 Tail = Body->GetMaterialIndex(TEXT("Car_Tail"));
	if (Tail != INDEX_NONE) TailMID = Body->CreateDynamicMaterialInstance(Tail);
	const int32 Head = Body->GetMaterialIndex(TEXT("Car_Light"));
	if (Head != INDEX_NONE) HeadMID = Body->CreateDynamicMaterialInstance(Head);

	Driver->SetSkeletalMesh(LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Characters/Jack/SK_Jack.SK_Jack")));
	Driver->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
	if (UBlyskuchAnimInstance* A = Cast<UBlyskuchAnimInstance>(Driver->GetAnimInstance()))
	{
		A->SetAnimSet(FBlyskuchCharacterData::Get().MakeSet(false));
		A->bSeated = true;
	}
	if (USoundBase* S = LoadObject<USoundBase>(nullptr, TEXT("/Game/Audio/S_Engine_Loop.S_Engine_Loop")))
	{
		Engine->SetSound(S);
	}
	CrashSound = LoadObject<USoundBase>(nullptr, TEXT("/Game/Audio/S_CarCrash.S_CarCrash"));
	GlassSound = LoadObject<USoundBase>(nullptr, TEXT("/Game/Audio/S_GlassBreak.S_GlassBreak"));
	ThudSound = LoadObject<USoundBase>(nullptr, TEXT("/Game/Audio/S_BodyThud.S_BodyThud"));
	Yaw = GetActorRotation().Yaw;
	BuildShell();
}

// ---------------------------------------------------------------------------------------------- damage
void ABlyskuchCar::BuildShell()
{
	// copy the body mesh (LOD 0, needs "Allow CPU Access") into the procedural shell that crashes can dent
	UStaticMesh* M = Body->GetStaticMesh();
	if (!M || !M->GetRenderData() || !M->GetRenderData()->LODResources.Num())
	{
		return;
	}
	const FStaticMeshLODResources& LOD = M->GetRenderData()->LODResources[0];
	if (!M->bAllowCPUAccess && FPlatformProperties::RequiresCookedData())
	{
		UE_LOG(LogTemp, Warning, TEXT("car: body mesh has no CPU access - no dents"));
		return;
	}
	const FIndexArrayView Indices = LOD.IndexBuffer.GetArrayView();
	const FPositionVertexBuffer& PosBuf = LOD.VertexBuffers.PositionVertexBuffer;
	const FStaticMeshVertexBuffer& VB = LOD.VertexBuffers.StaticMeshVertexBuffer;
	const FColorVertexBuffer& CB = LOD.VertexBuffers.ColorVertexBuffer;
	if (Indices.Num() == 0 || PosBuf.GetNumVertices() == 0) return;
	const bool bColors = CB.GetNumVertices() == PosBuf.GetNumVertices();
	Sections.SetNum(LOD.Sections.Num());
	for (int32 Si = 0; Si < LOD.Sections.Num(); ++Si)
	{
		const FStaticMeshSection& Sec = LOD.Sections[Si];
		FShellSection& S = Sections[Si];
		TMap<uint32, int32> Remap;
		for (uint32 i = Sec.FirstIndex; i < Sec.FirstIndex + Sec.NumTriangles * 3; ++i)
		{
			const uint32 V = Indices[i];
			int32* Found = Remap.Find(V);
			if (!Found)
			{
				const int32 N = S.Base.Add(FVector(PosBuf.VertexPosition(V)));
				S.Normals.Add(FVector(VB.VertexTangentZ(V)));
				S.UV.Add(FVector2D(VB.GetVertexUV(V, 0)));
				S.Colors.Add(bColors ? FLinearColor(CB.VertexColor(V)) : FLinearColor::White);
				Found = &Remap.Add(V, N);
			}
			S.Tris.Add(*Found);
		}
		S.Pos = S.Base;
		const TArray<FProcMeshTangent> NoTangents;
		Shell->CreateMeshSection_LinearColor(Si, S.Pos, S.Tris, S.Normals, S.UV, S.Colors, NoTangents, false);
		Shell->SetMaterial(Si, Body->GetMaterial(Sec.MaterialIndex));
		if (M->GetStaticMaterials().IsValidIndex(Sec.MaterialIndex) &&
			M->GetStaticMaterials()[Sec.MaterialIndex].MaterialSlotName.ToString().Contains(TEXT("Glass")))
		{
			GlassSection = Si;
		}
	}
	// the lights keep their dynamic materials (brake / head light glow)
	for (int32 Si = 0; Si < LOD.Sections.Num(); ++Si)
	{
		const int32 Mi = LOD.Sections[Si].MaterialIndex;
		if (HeadMID && Body->GetMaterial(Mi) == HeadMID) Shell->SetMaterial(Si, HeadMID);
		if (TailMID && Body->GetMaterial(Mi) == TailMID) Shell->SetMaterial(Si, TailMID);
	}
	Shell->SetVisibility(true);
	Body->SetVisibility(false, false);
	Shell->SetVisibility(true);
	UE_LOG(LogTemp, Display, TEXT("car: deformable shell %d sections, %d verts"), Sections.Num(), PosBuf.GetNumVertices());
}

void ABlyskuchCar::Dent(const FVector& P, const FVector& Push, float Depth, float Radius)
{
	if (Sections.Num() == 0 || Depth <= 0.f) return;
	const float R2 = Radius * Radius;
	for (int32 Si = 0; Si < Sections.Num(); ++Si)
	{
		FShellSection& S = Sections[Si];
		bool bAny = false;
		for (int32 i = 0; i < S.Pos.Num(); ++i)
		{
			const float D2 = FVector::DistSquared(S.Pos[i], P);
			if (D2 >= R2) continue;
			const float W = FMath::Square(1.f - D2 / R2);
			// crumple: a position hash (equal on every copy of a split vertex, so the seams stay closed)
			const FVector& B = S.Base[i];
			const float H = FMath::Frac(FMath::Sin(B.X * 0.1731f + B.Y * 0.2113f + B.Z * 0.1379f) * 43758.547f);
			FVector NewP = S.Pos[i] + Push * (Depth * W * (0.75f + 0.5f * H));
			// never more than 30 cm from the original shape
			const FVector Off = NewP - B;
			if (Off.SizeSquared() > 30.f * 30.f) NewP = B + Off.GetSafeNormal() * 30.f;
			S.Pos[i] = NewP;
			bAny = true;
		}
		if (!bAny) continue;
		// normals from the dented triangles (shading shows the crumples)
		TArray<FVector> Acc;
		Acc.SetNumZeroed(S.Pos.Num());
		for (int32 t = 0; t + 2 < S.Tris.Num(); t += 3)
		{
			const int32 A = S.Tris[t], B2 = S.Tris[t + 1], C = S.Tris[t + 2];
			const FVector N = FVector::CrossProduct(S.Pos[C] - S.Pos[A], S.Pos[B2] - S.Pos[A]);
			Acc[A] += N;
			Acc[B2] += N;
			Acc[C] += N;
		}
		for (int32 i = 0; i < S.Pos.Num(); ++i)
		{
			const FVector N = Acc[i].GetSafeNormal();
			if (FVector::DistSquared(S.Pos[i], S.Base[i]) > 0.25f && !N.IsNearlyZero())
			{
				// keep the authored normal where nothing moved; blend in the new one on the dents
				S.Normals[i] = (FVector::DotProduct(N, S.Normals[i]) < 0.f ? -N : N);
			}
		}
		S.bDirty = true;
	}
	const TArray<FProcMeshTangent> NoTangents;
	for (int32 Si = 0; Si < Sections.Num(); ++Si)
	{
		FShellSection& S = Sections[Si];
		if (!S.bDirty) continue;
		S.bDirty = false;
		Shell->UpdateMeshSection_LinearColor(Si, S.Pos, S.Normals, S.UV, S.Colors, NoTangents);
	}
}

void ABlyskuchCar::PlayOneShot(USoundBase* Sound, float Volume, float Pitch)
{
	if (Sound) UGameplayStatics::PlaySoundAtLocation(this, Sound, GetActorLocation(), Volume, Pitch);
}

void ABlyskuchCar::Crash(const FVector& WorldPoint, const FVector& Normal, float Speed)
{
	if (Speed < 220.f || CrashCooldown > 0.f) return;
	CrashCooldown = 0.25f;
	// body space of the mesh (the shell is attached to Body)
	const FTransform BodyXf = Body->GetComponentTransform();
	FVector LP = BodyXf.InverseTransformPosition(WorldPoint);
	const FVector Push = BodyXf.InverseTransformVector(Normal).GetSafeNormal();
	// the hit point is on the box: pull it a little inside so the dent centres on the panel
	LP += Push * 10.f;
	const float Kmh = Speed * 0.036f;
	const float Depth = FMath::Clamp((Speed - 200.f) * 0.011f, 0.f, 26.f);
	const float Radius = FMath::Clamp(45.f + Speed * 0.025f, 45.f, 120.f);
	Dent(LP, Push, Depth, Radius);
	Damage = FMath::Min(1.f, Damage + FMath::Square(FMath::Max(Speed - 250.f, 0.f) / 3200.f) * 0.45f + 0.01f);
	// front hits break the headlights, hard ones the glass
	if (!bLightsBroken && LP.X > 150.f && Speed > 700.f)
	{
		bLightsBroken = true;
		for (USpotLightComponent* HL : Headlights) HL->SetVisibility(false);
	}
	if (!bGlassBroken && (Speed > 1400.f || Damage > 0.55f) && GlassSection != INDEX_NONE)
	{
		bGlassBroken = true;
		Shell->SetMeshSectionVisible(GlassSection, false);
		PlayOneShot(GlassSound, 0.9f, FMath::FRandRange(0.92f, 1.08f));
	}
	PlayOneShot(CrashSound, FMath::Clamp(0.35f + Speed / 2500.f, 0.35f, 1.4f), FMath::FRandRange(0.9f, 1.1f) * (Speed < 600.f ? 1.25f : 1.f));
	Shake = FMath::Max(Shake, FMath::Clamp(Speed / 1500.f, 0.2f, 1.5f));
	// the body takes the knock
	LeanPitch += FMath::Clamp(Push.X * Speed / 400.f, -6.f, 6.f);
	LeanRoll += FMath::Clamp(-Push.Y * Speed / 400.f, -6.f, 6.f);
	if (IsWrecked())
	{
		Engine->Stop();
		bLightsBroken = true;
		for (USpotLightComponent* HL : Headlights) HL->SetVisibility(false);
	}
	UE_LOG(LogTemp, Display, TEXT("car: crash %.0f km/h, damage %.2f"), Kmh, Damage);
}

void ABlyskuchCar::OnHitPedestrian(const FVector& LocalPoint, float Speed)
{
	// a person is soft: a shallow dent on the bonnet edge, little damage
	const FVector WorldP = GetActorTransform().TransformPosition(FVector(FMath::Max(LocalPoint.X, 180.f), LocalPoint.Y, 20.f));
	const FTransform BodyXf = Body->GetComponentTransform();
	Dent(BodyXf.InverseTransformPosition(WorldP), FVector(-1, 0, -0.3f).GetSafeNormal(), FMath::Clamp(Speed * 0.003f, 1.f, 6.f), 40.f);
	Damage = FMath::Min(1.f, Damage + 0.02f);
	PlayOneShot(ThudSound, FMath::Clamp(0.5f + Speed / 2000.f, 0.5f, 1.2f), FMath::FRandRange(0.9f, 1.1f));
	Shake = FMath::Max(Shake, 0.35f);
}

FVector ABlyskuchCar::GetCarVelocity() const
{
	return FRotator(0, Yaw, 0).Vector() * ForwardSpeed + FVector(Lateral, 0.f);
}

void ABlyskuchCar::Repair()
{
	Damage = 0.f;
	bLightsBroken = false;
	bGlassBroken = false;
	const TArray<FProcMeshTangent> NoTangents;
	for (int32 Si = 0; Si < Sections.Num(); ++Si)
	{
		FShellSection& S = Sections[Si];
		if (S.Pos == S.Base) continue;
		S.Pos = S.Base;
		Shell->UpdateMeshSection_LinearColor(Si, S.Pos, S.Normals, S.UV, S.Colors, NoTangents);
	}
	// fresh normals: rebuild from the mesh
	if (Sections.Num())
	{
		Shell->ClearAllMeshSections();
		Sections.Reset();
		GlassSection = INDEX_NONE;
		BuildShell();
	}
	if (GlassSection != INDEX_NONE) Shell->SetMeshSectionVisible(GlassSection, true);
}

void ABlyskuchCar::SetDriver(bool bOccupied)
{
	bDriver = bOccupied;
	Driver->SetVisibility(bOccupied);
	if (bOccupied)
	{
		LookIdle = 10.f;
		if (Engine->Sound && !IsWrecked()) Engine->Play();
	}
	else
	{
		Engine->Stop();
		AutoPoints.Reset();
	}
}

void ABlyskuchCar::PlaceAt(const FVector& Location, float InYaw)
{
	if (Damage > 0.f) Repair();
	Yaw = InYaw;
	ForwardSpeed = 0.f;
	AutoPoints.Reset();
	Lateral = FVector2D::ZeroVector;
	VerticalSpeed = 0.f;
	SetActorLocationAndRotation(Location + FVector(0, 0, RideHeight + 30.f), FRotator(0, Yaw, 0), false, nullptr, ETeleportType::TeleportPhysics);
	HoldTime = 0.01f;
	if (AController* C = GetController())
	{
		C->SetControlRotation(FRotator(-10.f, Yaw, 0));
	}
}

FVector ABlyskuchCar::GetDriverDoor() const
{
	return GetActorTransform().TransformPosition(FVector(10.f, -110.f, 0.f));
}

FVector ABlyskuchCar::GetExitPoint() const
{
	return GetActorTransform().TransformPosition(FVector(10.f, -175.f, 0.f));
}

void ABlyskuchCar::SetAutopilot(const TArray<FVector>& Points, float Speed)
{
	AutoPoints = Points;
	AutoSpeed = Speed;
	AutoIndex = 0;
}

void ABlyskuchCar::ReadInput(float Dt, float& Throttle, float& Brake, float& Steer, bool& bHandbrake)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC || !bInputEnabled)
	{
		return;
	}
	auto Key = [PC](const FKey& K) { return PC->IsInputKeyDown(K) ? 1.f : 0.f; };
	Throttle = FMath::Clamp(Key(EKeys::W) + Key(EKeys::Up) + PC->GetInputAnalogKeyState(EKeys::Gamepad_RightTriggerAxis), 0.f, 1.f);
	Brake = FMath::Clamp(Key(EKeys::S) + Key(EKeys::Down) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftTriggerAxis), 0.f, 1.f);
	Steer = FMath::Clamp(Key(EKeys::D) - Key(EKeys::A) + Key(EKeys::Right) - Key(EKeys::Left) + PC->GetInputAnalogKeyState(EKeys::Gamepad_LeftX), -1.f, 1.f);
	bHandbrake = PC->IsInputKeyDown(EKeys::SpaceBar) || PC->IsInputKeyDown(EKeys::Gamepad_FaceButton_Right);
}

void ABlyskuchCar::Autopilot(float& Throttle, float& Brake, float& Steer)
{
	const FVector L = GetActorLocation();
	while (AutoIndex < AutoPoints.Num() - 1 && FVector::Dist2D(AutoPoints[AutoIndex], L) < FMath::Max(1500.f, ForwardSpeed * 0.9f))
	{
		++AutoIndex;
	}
	if (!AutoPoints.IsValidIndex(AutoIndex) || (AutoIndex == AutoPoints.Num() - 1 && FVector::Dist2D(AutoPoints.Last(), L) < 800.f))
	{
		Brake = 1.f;
		return;
	}
	const FVector To = (AutoPoints[AutoIndex] - L).GetSafeNormal2D();
	const float Err = FMath::FindDeltaAngleDegrees(Yaw, FMath::RadiansToDegrees(FMath::Atan2(To.Y, To.X)));
	Steer = FMath::Clamp(Err / 25.f, -1.f, 1.f);
	const float Want = AutoSpeed * FMath::Lerp(1.f, 0.4f, FMath::Clamp(FMath::Abs(Err) / 60.f, 0.f, 1.f));
	Throttle = ForwardSpeed < Want ? 1.f : 0.f;
	Brake = ForwardSpeed > Want + 300.f ? 0.6f : 0.f;
}

void ABlyskuchCar::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Dt = FMath::Min(DeltaSeconds, 0.05f);
	UWorld* W = GetWorld();

	float Throttle = 0.f, Brake = 0.f, Steer = 0.f;
	bool bHandbrake = !bDriver;
	float MX = 0.f, MY = 0.f;
	bool bLooked = false;
	if (bDriver)
	{
		ReadInput(Dt, Throttle, Brake, Steer, bHandbrake);
		if (IsWrecked())
		{
			Throttle = 0.f;   // the engine is dead: it only rolls and steers
		}
		if (AutoPoints.Num() > 0)
		{
			Autopilot(Throttle, Brake, Steer);
			bHandbrake = false;
		}
		if (APlayerController* PC = Cast<APlayerController>(GetController()))
		{
			if (bInputEnabled)
			{
				PC->GetInputMouseDelta(MX, MY);
				MX += PC->GetInputAnalogKeyState(EKeys::Gamepad_RightX) * 2.f;
				MY += PC->GetInputAnalogKeyState(EKeys::Gamepad_RightY) * 1.5f;
				bLooked = FMath::Abs(MX) + FMath::Abs(MY) > 0.01f;
			}
		}
	}

	CrashCooldown = FMath::Max(0.f, CrashCooldown - Dt);
	// a damaged car is slower and pulls less
	const float Health = 1.f - 0.55f * Damage;
	// ---- longitudinal
	float Accel = 0.f;
	bBraking = false;
	if (Throttle > 0.f)
	{
		if (ForwardSpeed < -60.f)
		{
			Accel += 1500.f * Throttle;
			bBraking = true;
		}
		else
		{
			// strong pull at low speed, fading towards the top speed
			const float K = FMath::Clamp(ForwardSpeed / MaxSpeed, 0.f, 1.f);
			Accel += Throttle * FMath::Lerp(720.f, 60.f, K * K) * Health;
		}
	}
	if (Brake > 0.f)
	{
		if (ForwardSpeed > 60.f)
		{
			Accel -= 1500.f * Brake;
			bBraking = true;
		}
		else if (ForwardSpeed > -MaxReverse)
		{
			Accel -= 450.f * Brake;
		}
	}
	// rolling resistance + air drag
	Accel -= FMath::Sign(ForwardSpeed) * (Throttle > 0.f ? 30.f : 120.f) + ForwardSpeed * FMath::Abs(ForwardSpeed) * 0.000012f;
	if (bHandbrake)
	{
		Accel -= FMath::Sign(ForwardSpeed) * 850.f;
		bBraking |= bDriver;
	}
	const float Prev = ForwardSpeed;
	ForwardSpeed += Accel * Dt;
	if ((Throttle == 0.f || bHandbrake) && Prev * ForwardSpeed < 0.f) ForwardSpeed = 0.f;   // brakes stop, they do not reverse
	ForwardSpeed = FMath::Clamp(ForwardSpeed, -MaxReverse, MaxSpeed * Health);

	// ---- steering: less lock at speed; the wheel turns in over ~0.3 s and comes back quicker
	const float AbsV = FMath::Abs(ForwardSpeed);
	const float Kv = FMath::Clamp(AbsV / 3500.f, 0.f, 1.f);
	const float MaxSteer = FMath::Lerp(34.f, 6.f, FMath::Sqrt(Kv));
	const bool bCentring = Steer == 0.f || Steer * SteerAngle < 0.f;
	SteerAngle = FMath::FInterpTo(SteerAngle, Steer * MaxSteer, Dt, bCentring ? 9.f : 5.f);
	const bool bGround = HoldTime <= 0.f && VerticalSpeed == 0.f;
	if (bGround)
	{
		float YawRate = FMath::RadiansToDegrees(ForwardSpeed * FMath::Tan(FMath::DegreesToRadians(SteerAngle)) / Wheelbase);
		// the tyres give ~0.95 g sideways: at speed the car cannot turn faster than that allows (no more spinning
		// round on the spot at 100 km/h); the handbrake lets the rear go and the car rotates into a drift
		const float GripAcc = bHandbrake ? 1300.f : 930.f;
		const float MaxYaw = FMath::RadiansToDegrees(GripAcc / FMath::Max(AbsV, 250.f));
		YawRate = FMath::Clamp(YawRate, -MaxYaw, MaxYaw);
		if (bHandbrake && AbsV > 600.f) YawRate *= 1.35f;
		Yaw += YawRate * Dt;
	}
	const FVector Fwd = FRotator(0, Yaw, 0).Vector();
	const FVector Right = FRotator(0, Yaw + 90.f, 0).Vector();

	// ---- tyre grip: the sideways speed dies away (slowly with the handbrake = drift)
	if (bGround)
	{
		const float Grip = bHandbrake ? 1.2f : 9.f;
		Lateral *= FMath::Exp(-Grip * Dt);
	}
	if (bHandbrake && bGround && FMath::Abs(SteerAngle) > 3.f)
	{
		// the rear steps out: part of the forward speed becomes sideways
		const float Bleed = FMath::Abs(ForwardSpeed) * 0.35f * Dt;
		Lateral += FVector2D(Right) * (-FMath::Sign(SteerAngle) * Bleed);
	}

	// ---- move (horizontal sweep against the world)
	FVector Vel = Fwd * ForwardSpeed + FVector(Lateral, 0.f);
	if (HoldTime > 0.f) Vel = FVector::ZeroVector;
	FVector Delta = Vel * Dt;
	if (!Delta.IsNearlyZero())
	{
		FHitResult Hit;
		AddActorWorldOffset(FVector(Delta.X, Delta.Y, 0.f), true, &Hit);
		if (Hit.bBlockingHit && !Hit.bStartPenetrating && Hit.ImpactNormal.Z > 0.55f)
		{
			// rising ground ahead (ramp, bridge approach): step up and carry on
			AddActorWorldOffset(FVector(0, 0, 30.f), false);
			AddActorWorldOffset(FVector(Delta.X, Delta.Y, 0.f) * (1.f - Hit.Time), true);
		}
		else if (Hit.bBlockingHit && !Hit.bStartPenetrating)
		{
			const FVector N = FVector(Hit.Normal.X, Hit.Normal.Y, 0.f).GetSafeNormal();
			const float Into = FVector::DotProduct(Vel, -N);
			if (Into > 0.f)
			{
				// crash: lose most of the speed into the wall, slide along it; the body takes a dent
				Crash(Hit.ImpactPoint, N, Into);
				const FVector Slide = FVector::VectorPlaneProject(Vel, N) * 0.6f;
				ForwardSpeed = FVector::DotProduct(Slide, Fwd);
				const FVector Side = Slide - Fwd * ForwardSpeed;
				Lateral = FVector2D(Side) + FVector2D(N) * FMath::Min(Into * 0.15f, 300.f);
				const FVector Rest = FVector::VectorPlaneProject(Delta * (1.f - Hit.Time), N);
				AddActorWorldOffset(FVector(Rest.X, Rest.Y, 0.f) + N * 2.f, true);
			}
		}
		else if (Hit.bStartPenetrating)
		{
			// stuck inside something: push out
			AddActorWorldOffset(Hit.Normal * (Hit.PenetrationDepth + 2.f), false);
		}
	}

	// ---- ground: four wheel traces
	const FVector L = GetActorLocation();
	const FTransform Flat(FRotator(0, Yaw, 0), FVector(L.X, L.Y, L.Z - RideHeight));
	FCollisionQueryParams Q(SCENE_QUERY_STAT(CarGround), false, this);
	float H[4];
	int32 Hits = 0;
	for (int32 i = 0; i < 4; ++i)
	{
		const FVector P = Flat.TransformPosition(FVector(WheelPos[i].X, WheelPos[i].Y, 0.f));
		FHitResult Hit;
		if (W->LineTraceSingleByChannel(Hit, P + FVector(0, 0, 160.f), P - FVector(0, 0, 400.f), ECC_Visibility, Q))
		{
			H[i] = Hit.ImpactPoint.Z;
			++Hits;
		}
		else
		{
			H[i] = P.Z - 400.f;
		}
	}
	if (HoldTime > 0.f)
	{
		HoldTime += Dt;
		if (Hits >= 3 || HoldTime > 8.f)
		{
			HoldTime = 0.f;
		}
	}
	const float GroundZ = (H[0] + H[1] + H[2] + H[3]) * 0.25f;
	float Pitch = FMath::RadiansToDegrees(FMath::Atan(((H[0] + H[1]) - (H[2] + H[3])) * 0.5f / Wheelbase));
	float Roll = FMath::RadiansToDegrees(FMath::Atan(((H[0] + H[2]) - (H[1] + H[3])) * 0.5f / Track));
	float Z = L.Z - RideHeight;
	if (HoldTime <= 0.f)
	{
		if (Hits >= 2 && Z <= GroundZ + 8.f)
		{
			// on the ground: follow it (up at once for kerbs, down with a little spring)
			Z = GroundZ > Z ? FMath::FInterpTo(Z, GroundZ, Dt, 30.f) : FMath::FInterpTo(Z, GroundZ, Dt, 18.f);
			VerticalSpeed = 0.f;
		}
		else
		{
			// airborne
			VerticalSpeed -= 980.f * Dt;
			Z += VerticalSpeed * Dt;
			if (Hits >= 2 && Z <= GroundZ)
			{
				Z = GroundZ;
				ForwardSpeed *= 0.92f;
				VerticalSpeed = 0.f;
			}
			Pitch = FMath::Clamp(Pitch, -20.f, 20.f);
		}
	}
	// never sink into the sea floor
	Z = FMath::Max(Z, -2000.f);
	const FRotator Cur = GetActorRotation();
	const FRotator Want(FMath::Clamp(Pitch, -35.f, 35.f), Yaw, FMath::Clamp(Roll, -30.f, 30.f));
	FRotator NewRot = FMath::RInterpTo(Cur, Want, Dt, 12.f);
	NewRot.Yaw = Yaw;
	// body roll / squat from the forces (on the body only: the wheels stay on the road)
	LeanRoll = FMath::FInterpTo(LeanRoll, FMath::Clamp(SteerAngle * Kv * 0.12f, -3.f, 3.f), Dt, 5.f);
	LeanPitch = FMath::FInterpTo(LeanPitch, FMath::Clamp(Accel / 1500.f * 1.4f, -1.8f, 1.2f), Dt, 5.f);
	Body->SetRelativeRotation(FRotator(LeanPitch, 0.f, LeanRoll));
	Driver->SetRelativeRotation(FRotator(LeanPitch, -90.f, LeanRoll));
	SetActorLocationAndRotation(FVector(L.X, L.Y, Z + RideHeight), NewRot, false, nullptr, ETeleportType::TeleportPhysics);

	// ---- wheels
	WheelSpin = FMath::Fmod(WheelSpin + ForwardSpeed / WheelRadius * Dt, 2.f * PI);
	const float PlaneZ = Z;
	for (int32 i = 0; i < 4; ++i)
	{
		// each wheel drops into dips and rises over bumps a little (suspension)
		const float Off = FMath::Clamp(H[i] - (PlaneZ + (i < 2 ? 1.f : -1.f) * FMath::Tan(FMath::DegreesToRadians(Pitch)) * Wheelbase * 0.5f), -12.f, 12.f);
		WheelZ[i] = FMath::FInterpTo(WheelZ[i], Off, Dt, 20.f);
		const bool bRight = WheelPos[i].Y > 0.f;
		const float S = i < 2 ? SteerAngle : 0.f;
		const FQuat Q2 = FQuat(FVector::UpVector, FMath::DegreesToRadians(S)) * FQuat(FVector::RightVector, WheelSpin)
			* FQuat(FVector::UpVector, bRight ? PI : 0.f);
		Wheels[i]->SetRelativeLocationAndRotation(WheelPos[i] + FVector(0, 0, WheelZ[i] - RideHeight), Q2);
	}

	// ---- lights: headlights at night and in dark storms, brake lights
	bool bNight = false;
	for (TActorIterator<ABlyskuchWeather> It(W); It; ++It)
	{
		const float Hr = It->GetHourOfDay();
		bNight = Hr < 6.6f || Hr > 18.4f;
		break;
	}
	const bool bLights = bDriver && bNight && !bLightsBroken;
	for (USpotLightComponent* HL : Headlights)
	{
		if (HL->IsVisible() != bLights) HL->SetVisibility(bLights);
	}
	if (HeadMID) HeadMID->SetScalarParameterValue(TEXT("GlowStrength"), bLightsBroken ? 0.f : (bLights ? 40.f : 2.f));
	if (TailMID) TailMID->SetScalarParameterValue(TEXT("GlowStrength"), bBraking ? 60.f : (bLights ? 12.f : 1.5f));

	// ---- engine sound
	if (Engine->IsPlaying())
	{
		const float Gear = FMath::Fmod(FMath::Abs(ForwardSpeed) / 1100.f, 1.f);
		const float TargetRpm = FMath::Clamp(0.25f + Throttle * 0.25f + Gear * 0.5f, 0.2f, 1.f);
		Rpm = FMath::FInterpTo(Rpm, TargetRpm, Dt, 4.f);
		const float Rough = Damage > 0.3f ? FMath::Sin(GetWorld()->GetTimeSeconds() * 23.f) * 0.08f * Damage : 0.f;
		Engine->SetPitchMultiplier(0.7f + Rpm * 0.9f + Rough);
		Engine->SetVolumeMultiplier(0.45f + Throttle * 0.35f);
	}

	if (bDriver)
	{
		UpdateCamera(Dt, MX, MY, bLooked);
	}
}

void ABlyskuchCar::UpdateCamera(float Dt, float MX, float MY, bool bLooked)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (!PC)
	{
		return;
	}
	FRotator Rot = PC->GetControlRotation();
	if (bLooked)
	{
		LookIdle = 0.f;
		Rot.Yaw += MX * 0.45f;
		Rot.Pitch = FMath::ClampAngle(FRotator::NormalizeAxis(Rot.Pitch + MY * 0.45f), -50.f, 20.f);
	}
	else
	{
		LookIdle += Dt;
	}
	if (LookIdle > 1.2f)
	{
		// swing back behind the car (behind the direction of travel when reversing fast)
		const float Behind = ForwardSpeed < -400.f ? Yaw + 180.f : Yaw;
		const float K = FMath::Clamp((LookIdle - 1.2f) * 0.8f, 0.f, 1.f) * FMath::Clamp(FMath::Abs(ForwardSpeed) / 500.f, 0.3f, 1.f);
		Rot.Yaw = FMath::FixedTurn(Rot.Yaw, Behind, FMath::Abs(FMath::FindDeltaAngleDegrees(Rot.Yaw, Behind)) * K * 3.f * Dt + 0.01f);
		Rot.Pitch = FMath::FInterpTo(FRotator::NormalizeAxis(Rot.Pitch), -9.f, Dt, 1.5f * K);
	}
	Rot.Roll = 0.f;
	PC->SetControlRotation(Rot);
	// crash shake on the camera arm
	if (Shake > 0.f)
	{
		Shake = FMath::Max(0.f, Shake - Dt * 2.5f);
		const float T = GetWorld()->GetTimeSeconds();
		Arm->SocketOffset = FVector(0.f, FMath::Sin(T * 61.f) * 9.f, FMath::Sin(T * 47.f + 1.3f) * 7.f) * Shake;
	}
	else if (!Arm->SocketOffset.IsNearlyZero())
	{
		Arm->SocketOffset = FVector::ZeroVector;
	}
	const float Kv = FMath::Clamp(FMath::Abs(ForwardSpeed) / MaxSpeed, 0.f, 1.f);
	Arm->TargetArmLength = FMath::FInterpTo(Arm->TargetArmLength, 700.f + Kv * 160.f, Dt, 2.f);
	Camera->SetFieldOfView(FMath::FInterpTo(Camera->FieldOfView, 74.f + Kv * 12.f, Dt, 2.f));
}

#include "Character/BlyskuchCrowd.h"

#include "Character/BlyskuchAnimInstance.h"
#include "Character/BlyskuchCharacterData.h"
#include "Character/BlyskuchRagdoll.h"
#include "Vehicle/BlyskuchCar.h"
#include "World/BlyskuchRoadGraph.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"

namespace
{
	constexpr float SpawnMin = 3500.f;
	constexpr float SpawnMax = 11000.f;
	constexpr float Despawn = 15000.f;
}

ABlyskuchPedestrian::ABlyskuchPedestrian()
{
	PrimaryActorTick.bCanEverTick = false;
	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;
	Mesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Mesh"));
	Mesh->SetupAttachment(Root);
	Mesh->SetRelativeRotation(FRotator(0, -90.f, 0));
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	Mesh->bEnableUpdateRateOptimizations = true;
	Mesh->SetCastShadow(true);
	Mesh->bCastDynamicShadow = true;
	Mesh->SetCachedMaxDrawDistance(22000.f);
	Mesh->LDMaxDrawDistance = 22000.f;
}

ABlyskuchCrowd::ABlyskuchCrowd()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void ABlyskuchCrowd::BeginPlay()
{
	Super::BeginPlay();
	Rng.Initialize(int32(FPlatformTime::Cycles() & 0x7fffffff));
	for (const FBlyskuchCharacterData::FNpc& N : FBlyskuchCharacterData::Get().Npcs)
	{
		// (the construction worker wears a welding visor down over his face: not for a street crowd)
		if (N.Name.Contains(TEXT("Construction"))) continue;
		if (USkeletalMesh* M = LoadObject<USkeletalMesh>(nullptr, *N.Mesh))
		{
			Meshes.Add(M);
			MeshFemale.Add(N.bFemale);
			MeshNames.Add(N.Name);
		}
	}
	UE_LOG(LogTemp, Display, TEXT("crowd: %d avatars, road graph %d nodes"), Meshes.Num(), FBlyskuchRoadGraph::Get().Num());
}

FVector ABlyskuchCrowd::SidewalkPoint(int32 A, int32 B, float T, float Side) const
{
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	const FVector PA = G.Pos(A), PB = G.Pos(B);
	const FVector Dir = (PB - PA).GetSafeNormal2D();
	const FVector Rt(-Dir.Y, Dir.X, 0.f);
	const FBlyskuchRoadNode& NA = G.Node(A);
	const FBlyskuchRoadNode& NB = G.Node(B);
	const float W = FMath::Lerp(float(NA.Width), float(NB.Width), T) * 50.f;              // half the road, cm
	const float SW = FMath::Lerp(float(NA.Sidewalk), float(NB.Sidewalk), T) * 10.f;       // sidewalk, cm
	return FMath::Lerp(PA, PB, T) + Rt * Side * (W + FMath::Max(SW, 120.f) * 0.5f);
}

bool ABlyskuchCrowd::SpawnOne(const FVector& Center, float MinDist, float MaxDist)
{
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	if (!G.IsLoaded() || Meshes.Num() == 0) return false;
	TArray<int32> Cand;
	G.Query(FVector2D(Center), MaxDist, Cand);
	auto Walkable = [&G](int32 n)
	{
		const FBlyskuchRoadNode& N = G.Node(n);
		return (N.Flags & FBlyskuchRoadGraph::FlagTown) && N.Sidewalk > 0 && !(N.Flags & (FBlyskuchRoadGraph::FlagBridge | FBlyskuchRoadGraph::FlagTunnel));
	};
	for (int32 Try = 0; Try < 12 && Cand.Num() > 0; ++Try)
	{
		const int32 A = Cand[Rng.RandHelper(Cand.Num())];
		if (!Walkable(A) || FVector::Dist2D(G.Pos(A), Center) < MinDist) continue;
		const TConstArrayView<int32> L = G.Links(A);
		if (L.Num() == 0) continue;
		const int32 B = L[Rng.RandHelper(L.Num())];
		if (!Walkable(B)) continue;

		const int32 Mi = Rng.RandHelper(Meshes.Num());
		FActorSpawnParameters SP;
		SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		ABlyskuchPedestrian* P = GetWorld()->SpawnActor<ABlyskuchPedestrian>(G.Pos(A), FRotator::ZeroRotator, SP);
		if (!P) return false;
		P->A = A;
		P->B = B;
		P->T = Rng.FRand();
		P->Side = Rng.FRand() < 0.5f ? -1.f : 1.f;
		P->bFemale = MeshFemale[Mi];
		P->Reflex = Rng.FRand();
		P->Mesh->SetSkeletalMesh(Meshes[Mi]);
		P->Mesh->SetAnimInstanceClass(UBlyskuchAnimInstance::StaticClass());
		const FBlyskuchCharacterData& CD = FBlyskuchCharacterData::Get();
		const bool bFast = !P->bFemale && Rng.FRand() < 0.5f;
		const TCHAR* Walk = P->bFemale ? TEXT("f_walk_neutral_01") : bFast ? TEXT("m_walk_fast_01") : TEXT("m_walk_neutral_01");
		const TCHAR* IdleNames[] = { TEXT("_idle_neutral_01"), TEXT("_cell_phone_textmessage"), TEXT("_idle_look_around_01"), TEXT("_idle_breathe_01") };
		FString Idle = FString(P->bFemale ? TEXT("f") : TEXT("m")) + IdleNames[Rng.RandHelper(P->bFemale ? 2 : 4)];
		if (UBlyskuchAnimInstance* AI = Cast<UBlyskuchAnimInstance>(P->Mesh->GetAnimInstance()))
		{
			AI->SetAnimSet(CD.MakeSet(P->bFemale, Walk, *Idle));
		}
		const float Clip = CD.AnimSpeed(Walk, 120.f);
		P->Speed = Clip * Rng.FRandRange(0.88f, 1.05f);
		// some people stand around for a while
		if (Rng.FRand() < 0.22f) P->Pause = Rng.FRandRange(6.f, 30.f);
		P->Pos = SidewalkPoint(A, B, P->T, P->Side);
		P->GroundZ = P->Pos.Z;
		const FVector Dir = (G.Pos(B) - G.Pos(A)).GetSafeNormal2D();
		P->CurYaw = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
		P->SetActorLocationAndRotation(P->Pos, FRotator(0, P->CurYaw, 0));
		People.Add(P);
		return true;
	}
	return false;
}

void ABlyskuchCrowd::Refill(float Radius)
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->GetPawn()) return;
	const FVector C = PC->GetPawn()->GetActorLocation();
	const int32 Target = Radius > 0.f ? FMath::Min(People.Num() + 8, MaxPedestrians + 8) : MaxPedestrians;
	for (int32 i = 0; i < Target * 3 && People.Num() < Target; ++i)
	{
		SpawnOne(C, 500.f, Radius > 0.f ? Radius : SpawnMax);
	}
}

void ABlyskuchCrowd::StepPedestrian(ABlyskuchPedestrian* P, float Dt, const FVector& Player, const FVector& CarPos, const FVector& CarVel)
{
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	float Want = P->Speed;
	bool bRun = false;

	// a fast car heading our way: run off to the side (the alert ones; the others are too slow and get hit)
	if (P->Dodge <= 0.f && P->Reflex > 0.35f && CarVel.SizeSquared2D() > 500.f * 500.f)
	{
		const FVector Rel = P->Pos - CarPos;
		const FVector V = CarVel.GetSafeNormal2D();
		const float Ahead = FVector::DotProduct(Rel, V);
		const float Off = FVector::CrossProduct(V, Rel).Z;
		if (Ahead > -100.f && Ahead < 300.f + 900.f * P->Reflex && FMath::Abs(Off) < 260.f && FMath::Abs(Rel.Z) < 400.f)
		{
			P->Dodge = 1.1f;
			P->DodgeDir = FVector(-V.Y, V.X, 0.f) * (Off >= 0.f ? 1.f : -1.f);
			P->Pause = 0.f;
		}
	}
	FVector Target;
	if (P->Dodge > 0.f)
	{
		P->Dodge -= Dt;
		Target = P->Pos + P->DodgeDir * 520.f * Dt;
		Want = 520.f;
		bRun = true;
		if (P->Dodge <= 0.f)
		{
			// carry on from wherever we ended up: re-snap T to the segment
			const FVector PA = G.Pos(P->A), PB = G.Pos(P->B);
			const FVector AB = PB - PA;
			P->T = FMath::Clamp(FVector::DotProduct(P->Pos - PA, AB) / FMath::Max(AB.SizeSquared(), 1.0), 0.0, 1.0);
		}
	}
	else
	{
		// Jack in the way (within 1.2 m ahead): wait
		const FVector ToPlayer = Player - P->Pos;
		const FVector Fwd = FRotator(0, P->CurYaw, 0).Vector();
		const bool bBlocked = ToPlayer.SizeSquared2D() < 120.f * 120.f && FVector::DotProduct(ToPlayer, Fwd) > 0.f && FMath::Abs(ToPlayer.Z) < 200.f;
		if (P->Pause > 0.f)
		{
			P->Pause -= Dt;
			Want = 0.f;
		}
		else if (bBlocked)
		{
			Want = 0.f;
		}
		else
		{
			const float Len = FMath::Max(FVector::Dist2D(G.Pos(P->A), G.Pos(P->B)), 50.0);
			P->T += P->Speed * Dt / Len;
			while (P->T >= 1.f)
			{
				// at a node: carry on along another sidewalk (not straight back unless it is a dead end)
				const int32 Prev = P->A;
				const int32 Cur = P->B;
				TArray<int32, TInlineAllocator<6>> Next;
				const FVector In = (G.Pos(Cur) - G.Pos(Prev)).GetSafeNormal2D();
				int32 Straight = INDEX_NONE;
				float BestDot = -2.f;
				for (int32 n : G.Links(Cur))
				{
					const FBlyskuchRoadNode& N = G.Node(n);
					if (n == Prev || !(N.Flags & FBlyskuchRoadGraph::FlagTown) || N.Sidewalk == 0 || (N.Flags & FBlyskuchRoadGraph::FlagBridge)) continue;
					Next.Add(n);
					const float D = FVector::DotProduct(In, (G.Pos(n) - G.Pos(Cur)).GetSafeNormal2D());
					if (D > BestDot)
					{
						BestDot = D;
						Straight = n;
					}
				}
				P->T -= 1.f;
				if (Next.Num() == 0)
				{
					// dead end: turn round (and stay on the same physical sidewalk)
					P->A = Cur;
					P->B = Prev;
					P->Side = -P->Side;
				}
				else
				{
					// mostly keep straight on; sometimes turn the corner
					const int32 Pick = (Straight != INDEX_NONE && BestDot > 0.7f && Rng.FRand() < 0.75f) ? Straight : Next[Rng.RandHelper(Next.Num())];
					P->A = Cur;
					P->B = Pick;
					// turning left/right keeps us on the outside of the corner: keep the side
				}
				if (Rng.FRand() < 0.04f) P->Pause = Rng.FRandRange(4.f, 14.f);
			}
		}
		Target = SidewalkPoint(P->A, P->B, P->T, P->Side);
	}

	// ground height (a trace now and then, smoothed)
	P->NextTrace -= Dt;
	if (P->NextTrace <= 0.f)
	{
		P->NextTrace = 0.3f + Rng.FRand() * 0.2f;
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(PedGround), false);
		if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(Target.X, Target.Y, Target.Z + 250.f), FVector(Target.X, Target.Y, Target.Z - 400.f), ECC_Visibility, Q))
		{
			P->GroundZ = Hit.ImpactPoint.Z;
		}
		else
		{
			P->GroundZ = Target.Z;
		}
	}
	FVector NewPos = FMath::VInterpTo(P->Pos, FVector(Target.X, Target.Y, P->Pos.Z), Dt, bRun ? 20.f : 6.f);
	NewPos.Z = FMath::FInterpTo(P->Pos.Z, P->GroundZ, Dt, 8.f);
	const FVector Moved = NewPos - P->Pos;
	P->Pos = NewPos;
	const float V2 = Moved.Size2D() / FMath::Max(Dt, 1e-3f);
	P->CurSpeed = FMath::FInterpTo(P->CurSpeed, FMath::Min(V2, Want + 50.f), Dt, 6.f);
	if (Moved.SizeSquared2D() > 0.25f)
	{
		const float Face = FMath::RadiansToDegrees(FMath::Atan2(Moved.Y, Moved.X));
		P->CurYaw = FMath::FixedTurn(P->CurYaw, Face, 360.f * Dt);
	}
	P->SetActorLocationAndRotation(P->Pos, FRotator(0, P->CurYaw, 0));
	if (UBlyskuchAnimInstance* AI = Cast<UBlyskuchAnimInstance>(P->Mesh->GetAnimInstance()))
	{
		AI->Speed = Want <= 0.f ? 0.f : P->CurSpeed;
	}
}

void ABlyskuchCrowd::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	if (!Pawn) return;
	const FVector Player = Pawn->GetActorLocation();
	FVector CarPos = FVector(1e9), CarVel = FVector::ZeroVector;
	ABlyskuchCar* Car = Cast<ABlyskuchCar>(Pawn);
	if (Car)
	{
		CarPos = Car->GetActorLocation();
		CarVel = Car->GetCarVelocity();
	}
	// remove the far ones
	for (int32 i = People.Num() - 1; i >= 0; --i)
	{
		ABlyskuchPedestrian* P = People[i];
		if (P && P->bDown) P->DownTime += Dt;
		if (!P || FVector::Dist2D(P->Pos, Player) > Despawn || FMath::Abs(P->Pos.Z - Player.Z) > 15000.f || P->DownTime > 90.f)
		{
			if (P) P->Destroy();
			People.RemoveAtSwap(i);
		}
	}
	// top up a few per second, out of the close range so they do not pop in under the camera
	SpawnClock += Dt;
	while (SpawnClock > 0.15f)
	{
		SpawnClock -= 0.15f;
		if (People.Num() < MaxPedestrians) SpawnOne(Player, SpawnMin, SpawnMax);
	}
	const float CarSpeed = CarVel.Size2D();
	for (ABlyskuchPedestrian* P : People)
	{
		if (P->bDown)
		{
			// keep the actor with the body so the distance checks work
			P->Pos = P->Mesh->GetComponentLocation();
			continue;
		}
		if (Car && CarSpeed > 250.f)
		{
			// the car's box (bumper to bumper, a little wider than the body) against the person's hips
			const FVector Local = Car->GetActorTransform().InverseTransformPosition(P->Pos + FVector(0, 0, 95.f));
			if (FMath::Abs(Local.X) < 250.f && FMath::Abs(Local.Y) < 112.f && FMath::Abs(Local.Z) < 170.f)
			{
				KnockDown(P, Car, CarVel, Local);
				continue;
			}
		}
		StepPedestrian(P, Dt, Player, CarPos, CarVel);
	}
}

void ABlyskuchCrowd::KnockDown(ABlyskuchPedestrian* P, ABlyskuchCar* Car, const FVector& CarVel, const FVector& Local)
{
	P->bDown = true;
	P->Dodge = 0.f;
	const float Speed = CarVel.Size2D();
	const FVector Dir = CarVel.GetSafeNormal2D();
	// thrown ahead of the car and up over the bonnet, pushed out to the side it was hit on
	const FVector Side = Car->GetActorRightVector() * FMath::Sign(Local.Y + 1.f) * Speed * 0.12f;
	const FVector Vel = Dir * Speed * 0.55f + Side + FVector(0, 0, 150.f + Speed * 0.12f);
	const FVector Spin = FVector::CrossProduct(FVector::UpVector, Dir) * FMath::Min(Speed / 300.f, 9.f);
	if (UBlyskuchAnimInstance* AI = Cast<UBlyskuchAnimInstance>(P->Mesh->GetAnimInstance())) AI->Speed = 0.f;
	if (!BlyskuchRagdoll::Throw(P->Mesh, Vel, Spin))
	{
		// no ragdoll: fall flat
		P->SetActorRotation(FRotator(-90.f, P->CurYaw, 0.f));
		P->Mesh->bPauseAnims = true;
	}
	Car->OnHitPedestrian(Local, Speed);
	UE_LOG(LogTemp, Display, TEXT("crowd: pedestrian hit at %.0f km/h"), Speed * 0.036f);
}

bool ABlyskuchCrowd::DebugKnockNearest(ABlyskuchCar* Car, const FVector& Where, float Speed, FVector& OutAt)
{
	ABlyskuchPedestrian* Best = nullptr;
	double BestD = 1e30;
	for (ABlyskuchPedestrian* P : People)
	{
		if (!P || P->bDown) continue;
		const double D = FVector::DistSquared(P->GetActorLocation(), Where);
		if (D < BestD) { BestD = D; Best = P; }
	}
	if (!Best || !Car) return false;
	OutAt = Best->GetActorLocation();
	const FVector Dir = (OutAt - Car->GetActorLocation()).GetSafeNormal2D();
	KnockDown(Best, Car, Dir * Speed, FVector(230.f, 10.f, 0.f));
	LastKnocked = Best;
	return true;
}

bool ABlyskuchCrowd::DebugLastBody(FVector& OutAt) const
{
	if (!LastKnocked.IsValid() || !LastKnocked->Mesh) return false;
	OutAt = LastKnocked->Mesh->Bounds.Origin;
	return true;
}

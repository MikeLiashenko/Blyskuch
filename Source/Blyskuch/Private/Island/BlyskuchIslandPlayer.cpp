// Story mode player: Jack on foot, his car, the pedestrians, the navigator route and fast travel.
#include "Island/BlyskuchIslandController.h"

#include "Island/BlyskuchFlyPawn.h"
#include "Character/BlyskuchJack.h"
#include "Character/BlyskuchCrowd.h"
#include "Vehicle/BlyskuchCar.h"
#include "City/BlyskuchCity.h"
#include "World/BlyskuchForest.h"
#include "World/BlyskuchRoadGraph.h"
#include "UI/SBlyskuchIslandHUD.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "TimerManager.h"

bool ABlyskuchIslandController::FindRoadSpot(const FVector& Location, FVector& OutCar, float& OutYaw, FVector& OutWalk) const
{
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	// prefer a town street with a sidewalk near the spot, else any road
	int32 N = G.FindNearest(Location, 60000.0, 1);
	if (N == INDEX_NONE) N = G.FindNearest(Location, 800000.0, 2);
	if (N == INDEX_NONE) return false;
	// away from junctions: the nearest plain road node with no other road within 30 m
	auto IsClear = [&G](int32 c)
	{
		const TConstArrayView<int32> CL = G.Links(c);
		if (CL.Num() != 2 || G.Links(CL[0]).Num() != 2 || G.Links(CL[1]).Num() != 2) return false;
		TArray<int32> Around;
		G.Query(FVector2D(G.Pos(c)), 3000.0, Around);
		for (int32 n : Around)
		{
			if (n == c || CL.Contains(n) || G.Links(CL[0]).Contains(n) || G.Links(CL[1]).Contains(n)) continue;
			return false;
		}
		return true;
	};
	if (!IsClear(N))
	{
		TArray<int32> Near;
		G.Query(FVector2D(G.Pos(N)), 15000.0, Near);
		double BestD = TNumericLimits<double>::Max();
		for (int32 c : Near)
		{
			if (!IsClear(c)) continue;
			if ((G.Node(c).Flags & FBlyskuchRoadGraph::FlagTown) != (G.Node(N).Flags & FBlyskuchRoadGraph::FlagTown)) continue;
			const double D = FVector::DistSquared2D(G.Pos(c), G.Pos(N));
			if (D < BestD)
			{
				BestD = D;
				N = c;
			}
		}
	}
	const TConstArrayView<int32> L = G.Links(N);
	FVector Dir = FVector(1, 0, 0);
	if (L.Num() > 0)
	{
		Dir = (G.Pos(L[0]) - G.Pos(N)).GetSafeNormal2D();
	}
	const FVector Right(-Dir.Y, Dir.X, 0.f);
	const FBlyskuchRoadNode& Nd = G.Node(N);
	const float HalfRoad = FMath::Max(float(Nd.Width) * 50.f, 300.f);
	OutYaw = FMath::RadiansToDegrees(FMath::Atan2(Dir.Y, Dir.X));
	// parked at the right-hand kerb
	OutCar = G.Pos(N) + Right * FMath::Max(HalfRoad - 130.f, 150.f);
	// on the sidewalk next to it, a few metres behind (or the verge on rural roads)
	const float Walk = HalfRoad + FMath::Max(float(Nd.Sidewalk) * 10.f, 140.f) * 0.5f;
	OutWalk = G.Pos(N) + Right * Walk - Dir * 380.f;
	return true;
}

TArray<FVector> ABlyskuchIslandController::RouteLanePoints() const
{
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	TArray<FVector> Out;
	const int32 Num = Route.Nodes.Num();
	if (Num < 2)
	{
		return Route.Points;
	}
	Out.Reserve(Num);
	for (int32 i = 0; i < Num; ++i)
	{
		const FVector A = G.Pos(Route.Nodes[FMath::Max(i - 1, 0)]);
		const FVector B = G.Pos(Route.Nodes[FMath::Min(i + 1, Num - 1)]);
		const FVector Dir = (B - A).GetSafeNormal2D();
		const FVector Right(-Dir.Y, Dir.X, 0.f);
		// middle of the right half: one lane on a two-lane road, the right carriageway on a highway
		const float Lane = FMath::Clamp(float(G.Node(Route.Nodes[i]).Width) * 25.f, 170.f, 900.f);
		Out.Add(G.Pos(Route.Nodes[i]) + Right * Lane);
	}
	return Out;
}

void ABlyskuchIslandController::SpawnPlayer(const FVector& Near)
{
	UWorld* W = GetWorld();
	FlyPawn = GetFlyPawn();
	FVector CarAt = Near, WalkAt = Near + FVector(0, 300, 0);
	float Yaw = 0.f;
	// Near = zero: start at Jack's home in Pine Cove - Jack on the garden path in front of the porch, his car in the drive
	// (hero.py: front door at x 7.5, drive x 18.8..24.8, porch steps at y -3.4)
	bool bHome = false;
	if (Near.IsNearlyZero() && City.IsValid())
	{
		FVector Door, Drive;
		if (City->HomePoint(FVector(7.5, -5.2, 0.0), Door) && City->HomePoint(FVector(21.8, -2.0, 0.0), Drive))
		{
			WalkAt = Door;
			CarAt = Drive;
			Yaw = City->HomeInwardYaw() + 180.f;   // the car's nose towards the street
			bHome = true;
		}
	}
	if (!bHome && !FindRoadSpot(Near.IsNearlyZero() && Places.Num() ? Places[0].Location : Near, CarAt, Yaw, WalkAt))
	{
		UE_LOG(LogTemp, Warning, TEXT("player: no road near %s"), *Near.ToString());
	}
	// the ground under the spawn points (the lot / drive mesh may not be streamed in yet: the terrain then)
	for (FVector* P : { &CarAt, &WalkAt })
	{
		FHitResult Hit;
		FCollisionQueryParams Q(SCENE_QUERY_STAT(SpawnGround), false);
		if (W->LineTraceSingleByChannel(Hit, *P + FVector(0, 0, 3000.f), *P - FVector(0, 0, 3000.f), ECC_Visibility, Q))
		{
			P->Z = Hit.ImpactPoint.Z;
		}
	}
	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	Car = W->SpawnActor<ABlyskuchCar>(CarAt + FVector(0, 0, 200.f), FRotator(0, Yaw, 0), SP);
	Jack = W->SpawnActor<ABlyskuchJack>(WalkAt + FVector(0, 0, 200.f), FRotator(0, Yaw + 60.f, 0), SP);
	if (Car.IsValid()) Car->PlaceAt(CarAt, Yaw);
	UE_LOG(LogTemp, Display, TEXT("player: car at %s yaw %.0f, Jack at %s"), *CarAt.ToString(), Yaw, *WalkAt.ToString());
	if (!FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoCrowd")))
	{
		Crowd = W->SpawnActor<ABlyskuchCrowd>(FVector::ZeroVector, FRotator::ZeroRotator);
	}
	if (Jack.IsValid())
	{
		Possess(Jack.Get());
		if (bHome)
		{
			// out of the front door, looking down the garden path to the street, the car in the drive on the left
			Jack->PlaceAt(WalkAt, Yaw - 15.f);
			SetControlRotation(FRotator(-10.f, Yaw - 30.f, 0.f));
		}
		else
		{
			// look at the car over Jack's shoulder
			Jack->PlaceAt(WalkAt, Yaw + 70.f);
			SetControlRotation(FRotator(-12.f, Yaw + 40.f, 0.f));
		}
		Mode = EBlyskuchPlayMode::OnFoot;
	}
	if (FlyPawn.IsValid())
	{
		FlyPawn->SetActorHiddenInGame(true);
		FlyPawn->SetActorEnableCollision(false);
	}
	if (City.IsValid()) City->BuildAround(WalkAt);
	if (Forest.IsValid()) Forest->BuildAround(WalkAt);
	ApplyGameInput();
}

bool ABlyskuchIslandController::CanEnterCar() const
{
	return Mode == EBlyskuchPlayMode::OnFoot && Jack.IsValid() && Car.IsValid()
		&& FVector::Dist(Jack->GetActorLocation() - FVector(0, 0, 90.f), Car->GetDriverDoor() - FVector(0, 0, ABlyskuchCar::RideHeight)) < 420.f;
}

void ABlyskuchIslandController::EnterCar()
{
	if (!CanEnterCar()) return;
	const float CamYaw = GetControlRotation().Yaw;
	Jack->SetActorHiddenInGame(true);
	Jack->SetActorEnableCollision(false);
	Jack->GetCharacterMovement()->DisableMovement();
	Possess(Car.Get());
	Car->SetDriver(true);
	SetControlRotation(FRotator(-10.f, CamYaw, 0.f));
	Mode = EBlyskuchPlayMode::Driving;
	PlayUISound(1, 0.5f);
}

void ABlyskuchIslandController::ExitCar()
{
	if (Mode != EBlyskuchPlayMode::Driving || !Car.IsValid() || !Jack.IsValid()) return;
	if (FMath::Abs(Car->GetForwardSpeed()) > 400.f) return;
	const float CamYaw = GetControlRotation().Yaw;
	Car->SetDriver(false);
	// get out on the driver's side; if that is blocked, the other side
	FVector Out = Car->GetExitPoint() + FVector(0, 0, 100.f);
	const FCollisionShape Capsule = FCollisionShape::MakeCapsule(32.f, 88.f);
	FCollisionQueryParams Q(SCENE_QUERY_STAT(JackExit), false, Car.Get());
	Q.AddIgnoredActor(Jack.Get());
	if (GetWorld()->OverlapAnyTestByChannel(Out, FQuat::Identity, ECC_Pawn, Capsule, Q))
	{
		Out = Car->GetActorTransform().TransformPosition(FVector(10.f, 175.f, 0.f)) + FVector(0, 0, 100.f);
	}
	Jack->SetActorLocationAndRotation(Out, FRotator(0, Car->GetActorRotation().Yaw - 90.f, 0), false, nullptr, ETeleportType::TeleportPhysics);
	Jack->SetActorHiddenInGame(false);
	Jack->SetActorEnableCollision(true);
	Jack->GetCharacterMovement()->SetMovementMode(MOVE_Walking);
	Possess(Jack.Get());
	SetControlRotation(FRotator(-12.f, CamYaw, 0.f));
	Mode = EBlyskuchPlayMode::OnFoot;
	PlayUISound(1, 0.5f);
}

void ABlyskuchIslandController::ToggleFly()
{
	if (!FlyPawn.IsValid()) return;
	if (Mode != EBlyskuchPlayMode::Fly)
	{
		ModeBeforeFly = Mode;
		const FVector CamLoc = PlayerCameraManager ? PlayerCameraManager->GetCameraLocation() : GetPlayerLocation();
		const FRotator CamRot = PlayerCameraManager ? PlayerCameraManager->GetCameraRotation() : GetControlRotation();
		if (Car.IsValid() && Mode == EBlyskuchPlayMode::Driving) Car->SetInputEnabled(false);
		FlyPawn->SetActorEnableCollision(true);
		Possess(FlyPawn.Get());
		FlyPawn->TeleportCamera(CamLoc, CamRot);
		Mode = EBlyskuchPlayMode::Fly;
	}
	else
	{
		APawn* Back = ModeBeforeFly == EBlyskuchPlayMode::Driving ? static_cast<APawn*>(Car.Get()) : static_cast<APawn*>(Jack.Get());
		if (!Back) return;
		FlyPawn->SetActorEnableCollision(false);
		Possess(Back);
		Mode = ModeBeforeFly;
		if (Car.IsValid()) Car->SetInputEnabled(true);
		SetControlRotation(FRotator(-12.f, Back->GetActorRotation().Yaw, 0.f));
	}
	ApplyGameInput();
}

void ABlyskuchIslandController::SetPawnInput(bool bEnabled)
{
	if (ABlyskuchFlyPawn* P = GetFlyPawn()) P->SetInputEnabled(bEnabled);
	if (Jack.IsValid()) Jack->SetInputEnabled(bEnabled);
	if (Car.IsValid()) Car->SetInputEnabled(bEnabled);
}

FVector ABlyskuchIslandController::GetPlayerLocation() const
{
	if (const APawn* P = GetPawn()) return P->GetActorLocation();
	return PlayerCameraManager ? PlayerCameraManager->GetCameraLocation() : FVector::ZeroVector;
}

float ABlyskuchIslandController::GetViewYaw() const
{
	return PlayerCameraManager ? PlayerCameraManager->GetCameraRotation().Yaw : GetControlRotation().Yaw;
}

float ABlyskuchIslandController::GetPlayerYaw() const
{
	if (Mode == EBlyskuchPlayMode::Fly) return GetControlRotation().Yaw;
	if (const APawn* P = GetPawn()) return P->GetActorRotation().Yaw;
	return 0.f;
}

float ABlyskuchIslandController::GetPlayerSpeed() const
{
	if (Mode == EBlyskuchPlayMode::Driving && Car.IsValid()) return FMath::Abs(Car->GetForwardSpeed());
	if (Mode == EBlyskuchPlayMode::Fly)
	{
		if (const ABlyskuchFlyPawn* F = GetFlyPawn()) return F->GetCurrentSpeed();
	}
	if (const APawn* P = GetPawn()) return P->GetVelocity().Size2D();
	return 0.f;
}

// ---------------------------------------------------------------------------------------------- fast travel
void ABlyskuchIslandController::FastTravel(const FVector& Target, const FString& Name)
{
	FVector CarAt, WalkAt;
	float Yaw = 0.f;
	if (!FindRoadSpot(Target, CarAt, Yaw, WalkAt)) return;
	if (Mode == EBlyskuchPlayMode::Fly) ToggleFly();
	if (Car.IsValid()) Car->PlaceAt(CarAt, Yaw);
	if (Mode == EBlyskuchPlayMode::OnFoot && Jack.IsValid())
	{
		Jack->PlaceAt(WalkAt, Yaw + 70.f);
		SetControlRotation(FRotator(-12.f, Yaw + 40.f, 0.f));
	}
	const FVector Here = Mode == EBlyskuchPlayMode::Driving ? CarAt : WalkAt;
	if (City.IsValid()) City->BuildAround(Here);
	if (Forest.IsValid()) Forest->BuildAround(Here);
	if (HUD.IsValid()) HUD->OnTeleported(Name);
	if (Crowd.IsValid())
	{
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this]() { if (Crowd.IsValid()) Crowd->Refill(); }), 1.0f, false);
	}
	if (Route.bActive && FVector::Dist2D(Route.Dest, Here) < 30000.f) ClearRoute();
	else if (Route.bActive) SetRouteTo(Route.Dest, Route.Name);
}

// ---------------------------------------------------------------------------------------------- navigator
void ABlyskuchIslandController::SetRouteToPlace(int32 Index)
{
	if (Places.IsValidIndex(Index)) SetRouteTo(Places[Index].Location, Places[Index].Name);
}

void ABlyskuchIslandController::ClearRoute()
{
	const float Arr = Route.Arrived;
	Route = FBlyskuchRoute();
	Route.Arrived = Arr;
}

void ABlyskuchIslandController::SetRouteTo(const FVector& InDest, const FString& InName)
{
	// copies: the caller may pass the current route's own fields
	const FVector Dest = InDest;
	const FString Name = InName;
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	const FVector From = GetPlayerLocation();
	const int32 A = G.FindNearest(From, 400000.0, 2);
	const int32 B = G.FindNearest(Dest, 400000.0, 2);
	TArray<int32> Path;
	const double T0 = FPlatformTime::Seconds();
	if (A == INDEX_NONE || B == INDEX_NONE || !G.FindPath(A, B, Path))
	{
		UE_LOG(LogTemp, Warning, TEXT("route to %s: no path"), *Name);
		return;
	}
	const float Arr = Route.Arrived;
	Route = FBlyskuchRoute();
	Route.Arrived = Arr;
	Route.bActive = true;
	Route.Name = Name;
	Route.Dest = Dest;
	Route.Nodes = Path;
	for (int32 n : Path) Route.Points.Add(G.Pos(n));
	Route.Progress = 0;
	UE_LOG(LogTemp, Display, TEXT("route to %s: %d nodes, %.1f ms"), *Name, Path.Num(), (FPlatformTime::Seconds() - T0) * 1000.0);
	UpdateRoute(0.f);
}

void ABlyskuchIslandController::UpdateRoute(float Dt)
{
	if (!Route.bActive || Route.Points.Num() == 0) return;
	const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
	const FVector P = GetPlayerLocation();
	TArray<FVector>& Pt = Route.Points;
	const int32 N = Pt.Num();

	// progress: the closest segment a little behind / ahead of the last one
	int32 Best = Route.Progress;
	float BestD = TNumericLimits<float>::Max();
	const int32 From = FMath::Max(1, Route.Progress - 3), To = FMath::Min(N - 1, Route.Progress + 40);
	for (int32 i = From; i <= To; ++i)
	{
		const float D = FMath::PointDistToSegment(FVector(P.X, P.Y, 0), FVector(Pt[i - 1].X, Pt[i - 1].Y, 0), FVector(Pt[i].X, Pt[i].Y, 0));
		if (D < BestD)
		{
			BestD = D;
			Best = i;
		}
	}
	if (N == 1)
	{
		Best = 0;
		BestD = FVector::Dist2D(P, Pt[0]);
	}
	Route.Progress = Best;

	// arrived?
	const float ToDest = FVector::Dist2D(P, Route.Dest);
	const float ToEnd = FVector::Dist2D(P, Pt.Last());
	if (ToDest < 4000.f || (Best >= N - 1 && ToEnd < 3000.f))
	{
		Route.Arrived = GameTime;
		ClearRoute();
		PlayUISound(2, 0.7f);
		return;
	}
	// off the route for a while: recompute from here
	Route.OffRoute = BestD > 4500.f ? Route.OffRoute + Dt : 0.f;
	if (Route.OffRoute > 2.5f)
	{
		SetRouteTo(Route.Dest, Route.Name);
		return;
	}

	// remaining distance
	float Rem = FVector::Dist2D(P, Pt[FMath::Min(Best, N - 1)]);
	for (int32 i = Best + 1; i < N; ++i) Rem += FVector::Dist2D(Pt[i - 1], Pt[i]);
	Route.Remaining = Rem;

	// next manoeuvre: a junction where the route bends by more than 30 degrees (measured over ~40 m)
	Route.TurnDir = 2;
	Route.TurnDist = Rem;
	Route.TurnAngle = 0.f;
	float Acc = FVector::Dist2D(P, Pt[FMath::Min(Best, N - 1)]);
	for (int32 k = Best; k < N - 1; ++k)
	{
		if (k > Best) Acc += FVector::Dist2D(Pt[k - 1], Pt[k]);
		if (Acc > 600000.f) break;
		if (k < 1 || G.Links(Route.Nodes[k]).Num() < 3) continue;
		const FVector In = (Pt[k] - Pt[FMath::Max(0, k - 2)]).GetSafeNormal2D();
		const FVector Out = (Pt[FMath::Min(N - 1, k + 2)] - Pt[k]).GetSafeNormal2D();
		const float Ang = FMath::RadiansToDegrees(FMath::Atan2(FVector::CrossProduct(In, Out).Z, FVector::DotProduct(In, Out)));
		if (FMath::Abs(Ang) > 30.f)
		{
			Route.TurnDir = Ang > 0.f ? 1 : -1;
			Route.TurnDist = Acc;
			Route.TurnAngle = Ang;
			break;
		}
	}
}

// ---------------------------------------------------------------------------------------------- shots
void ABlyskuchIslandController::PlayShot(const FVector& Loc, int32 PlayMode, float CamYaw, float CamPitch, int32 RoutePlace)
{
	if (!Jack.IsValid() || !Car.IsValid())
	{
		SpawnPlayer(Loc.IsNearlyZero() && Places.Num() ? Places[0].Location : Loc);
	}
	if (Mode == EBlyskuchPlayMode::Fly) ToggleFly();
	if (Car.IsValid()) Car->PlaceAt(Car->GetActorLocation() - FVector(0, 0, ABlyskuchCar::RideHeight), Car->GetActorRotation().Yaw);
	if (Mode == EBlyskuchPlayMode::Driving && PlayMode == 0) ExitCar();
	ClearRoute();
	FVector CarAt, WalkAt;
	float Yaw = 0.f;
	const FVector Where = Loc.IsNearlyZero() && Places.Num() ? Places[0].Location : Loc;
	if (FindRoadSpot(Where, CarAt, Yaw, WalkAt))
	{
		Car->PlaceAt(CarAt, Yaw);
		if (Mode == EBlyskuchPlayMode::OnFoot) Jack->PlaceAt(WalkAt, Yaw + 70.f);
	}
	if (City.IsValid()) City->BuildAround(Where);
	if (Forest.IsValid()) Forest->BuildAround(Where);
	if (PlayMode >= 1)
	{
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, PlayMode, CamYaw, CamPitch, RoutePlace]()
		{
			if (Mode == EBlyskuchPlayMode::OnFoot && Jack.IsValid() && Car.IsValid())
			{
				Jack->SetActorLocation(Car->GetDriverDoor() + FVector(0, 0, 10.f));
				EnterCar();
			}
			if (RoutePlace >= 0) SetRouteToPlace(RoutePlace);
			if (PlayMode == 2 && Car.IsValid() && Route.bActive)
			{
				Car->SetAutopilot(RouteLanePoints(), 1500.f);
			}
			if (Car.IsValid())
			{
				Car->SetCameraHold(CamYaw != 0.f ? 30.f : 0.f);
				SetControlRotation(FRotator(CamPitch, Car->GetActorRotation().Yaw + CamYaw, 0));
			}
		}), 0.6f, false);
	}
	else
	{
		if (RoutePlace >= 0) SetRouteToPlace(RoutePlace);
		SetControlRotation(FRotator(CamPitch, Yaw + 70.f + CamYaw, 0));
	}
	if (Crowd.IsValid())
	{
		FTimerHandle H2;
		GetWorldTimerManager().SetTimer(H2, FTimerDelegate::CreateWeakLambda(this, [this, RoutePlace]()
		{
			if (Crowd.IsValid()) Crowd->Refill(RoutePlace == -2 ? 2500.f : 0.f);
		}), 1.2f, false);
	}
}

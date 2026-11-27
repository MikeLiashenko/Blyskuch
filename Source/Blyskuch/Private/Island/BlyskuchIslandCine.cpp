// Intro film capture: -BlyskuchCine=<file> renders a list of camera clips frame by frame at a fixed 30 fps into
// Saved/Cine/<clip>/f_0000.png (no UI). Tools/intro/make_intro.py grades and encodes them into the intro movie.
//
// File lines ('#' comments):
//   clip <name> <seconds> storm <d0 km> <d1 km> <bearing0> <bearing1> <h0 m> <h1 m> <look0 m> <look1 m> [fov= ts= warm=]
//        camera around the most photogenic storm: distance / bearing from it (0 = north), height above the ground,
//        looking at its updraft at the given altitude; everything goes linearly from 0 to 1 over the clip
//   clip <name> <seconds> drive <dist km> <bearing> <fwd0 side0 up0> <fwd1 side1 up1> <look ahead m> <look up m> <km/h> [..]
//        Jack's car on the road nearest to the point dist/bearing from the storm, driving towards the storm; the camera
//        is in the car frame (m) and looks at a point ahead of the car
//   clip <name> <seconds> fly <X m> <Y m> <H m> <pitch> <yaw> <X1> <Y1> <H1> <pitch1> <yaw1> [..]
//        free camera, H above the ground
//   clip <name> <seconds> jack <0 = storm-relative | 1 = absolute> <dist km | X km> <bearing | Y km>
//        <cam fwd side up> <look fwd side up> <roll> <unused> <unused> <Jack yaw from facing the storm> [..]
//        Jack on foot by his car; camera in the frame from Jack towards the storm (m, from his capsule centre)
//   bolt <t s> <ahead m> <side m>   lightning for the clip above: strikes the ground ahead of the camera
//   spawn <x km> <y km>              a mature supercell there before filming starts

#include "Island/BlyskuchIslandController.h"
#include "Island/BlyskuchFlyPawn.h"
#include "Vehicle/BlyskuchCar.h"
#include "Character/BlyskuchJack.h"
#include "Weather/BlyskuchWeather.h"
#include "UI/SBlyskuchIslandHUD.h"
#include "World/BlyskuchRoadGraph.h"

#include "Camera/CameraActor.h"
#include "Camera/CameraComponent.h"
#include "Camera/PlayerCameraManager.h"
#include "Misc/App.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "UnrealClient.h"
#include "TimerManager.h"

namespace
{
	constexpr float CineFps = 30.f;
	constexpr int32 NeedBegin = MIN_int32;

	/** a country main road near Start whose roads lead towards the storm (some streets are not connected) */
	FVector FindCountryStart(FVector Start, const FVector& CineStorm)
	{
		// a start whose roads lead towards the storm (some streets are not connected to the network)
		{
			const FBlyskuchRoadGraph& G = FBlyskuchRoadGraph::Get();
			const int32 Goal = G.FindNearest(FMath::Lerp(Start, FVector(CineStorm.X, CineStorm.Y, 0.0), 0.7), 400000.0, 2);
			TArray<int32> Path;
			bool bOk = false;
			for (int32 Ring = 0; Ring <= 6 && !bOk; ++Ring)
			{
				const int32 Steps = Ring == 0 ? 1 : 8;
				for (int32 k = 0; k < Steps && !bOk; ++k)
				{
					const float Ang = 2.f * PI * k / Steps;
					const FVector Cand = Start + FVector(FMath::Cos(Ang), FMath::Sin(Ang), 0.0) * Ring * 50000.0;
					// a country main road (no town traffic, open view)
					TArray<int32> Near;
					G.Query(FVector2D(Cand), 250000.0, Near);
					int32 A0 = INDEX_NONE;
					double BestD = TNumericLimits<double>::Max();
					for (int32 n : Near)
					{
						const FBlyskuchRoadNode& Nd = G.Node(n);
						if ((Nd.Flags & (FBlyskuchRoadGraph::FlagTown | FBlyskuchRoadGraph::FlagBridge | FBlyskuchRoadGraph::FlagTunnel)) || (Nd.Type != 1 && Nd.Type != 3) || G.Links(n).Num() != 2) continue;
						const double Dd = FVector::DistSquared2D(G.Pos(n), Cand);
						if (Dd < BestD) { BestD = Dd; A0 = n; }
					}
					if (A0 != INDEX_NONE && Goal != INDEX_NONE && G.FindPath(A0, Goal, Path) && Path.Num() > 40)
					{
						Start = G.Pos(A0);
						bOk = true;
					}
				}
			}
			UE_LOG(LogTemp, Display, TEXT("cine: drive start %s at %.1f, %.1f km"), bOk ? TEXT("found") : TEXT("NOT found"), Start.X / 1e5, Start.Y / 1e5);
		}
		return Start;
	}
}

void ABlyskuchIslandController::StartCine(const FString& File)
{
	TArray<FString> Lines;
	FFileHelper::LoadFileToStringArray(Lines, *File);
	for (const FString& Raw : Lines)
	{
		FString L = Raw;
		int32 Hash;
		if (L.FindChar(TEXT('#'), Hash)) L.LeftInline(Hash);
		TArray<FString> T;
		L.TrimStartAndEnd().ParseIntoArrayWS(T);
		if (T.Num() >= 4 && T[0] == TEXT("clip"))
		{
			FBlyskuchCineClip& C = CineClips.AddDefaulted_GetRef();
			C.Name = T[1];
			C.Seconds = FCString::Atof(*T[2]);
			C.Type = T[3];
			C.Warmup = C.Type == TEXT("drive") ? 180 : 120;
			for (int32 i = 4; i < T.Num(); ++i)
			{
				FString K, V;
				if (T[i].Split(TEXT("="), &K, &V))
				{
					if (K == TEXT("fov")) C.Fov = FCString::Atof(*V);
					else if (K == TEXT("ts")) C.TimeScale = FCString::Atof(*V);
					else if (K == TEXT("warm")) C.Warmup = FCString::Atoi(*V);
				}
				else
				{
					C.P.Add(FCString::Atof(*T[i]));
				}
			}
		}
		else if (T.Num() >= 3 && T[0] == TEXT("spawn"))
		{
			const FVector At(FCString::Atof(*T[1]) * 100000.0, FCString::Atof(*T[2]) * 100000.0, 0.0);
			FTimerHandle HS;
			GetWorldTimerManager().SetTimer(HS, FTimerDelegate::CreateWeakLambda(this, [this, At]()
			{
				if (Weather.IsValid()) Weather->SpawnStorm(At, true);
			}), 8.f, false);
		}
		else if (T.Num() >= 4 && T[0] == TEXT("bolt") && CineClips.Num() > 0)
		{
			CineClips.Last().Bolts.Add({ FCString::Atof(*T[1]), FCString::Atof(*T[2]), FCString::Atof(*T[3]) });
		}
	}
	if (CineClips.Num() == 0)
	{
		UE_LOG(LogTemp, Error, TEXT("cine: no clips in %s"), *File);
		return;
	}
	CineDir = FPaths::ProjectSavedDir() / TEXT("Cine");
	if (HUD.IsValid())
	{
		HUD->SetVisibility(EVisibility::Collapsed);
	}

	FActorSpawnParameters SP;
	SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	ACameraActor* Cam = GetWorld()->SpawnActor<ACameraActor>(FVector::ZeroVector, FRotator::ZeroRotator, SP);
	if (UCameraComponent* CC = Cam->GetCameraComponent())
	{
		CC->bConstrainAspectRatio = false;
		FPostProcessSettings& PP = CC->PostProcessSettings;
		PP.bOverride_MotionBlurAmount = true;   PP.MotionBlurAmount = 0.55f;
		PP.bOverride_MotionBlurMax = true;      PP.MotionBlurMax = 4.f;
		PP.bOverride_VignetteIntensity = true;  PP.VignetteIntensity = 0.55f;
		PP.bOverride_BloomIntensity = true;     PP.BloomIntensity = 0.9f;
		PP.bOverride_FilmGrainIntensity = true; PP.FilmGrainIntensity = 0.f;
		PP.bOverride_SceneFringeIntensity = true; PP.SceneFringeIntensity = 0.6f;
		CC->PostProcessBlendWeight = 1.f;
	}
	CineCam = Cam;

	// let the world stream in at real time first, then switch to the fixed film clock
	FTimerHandle H;
	GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this]()
	{
		FApp::SetUseFixedTimeStep(true);
		FApp::SetFixedDeltaTime(1.0 / CineFps);
		CineClip = 0;
		CineFrame = NeedBegin;
	}), 18.f, false);
	UE_LOG(LogTemp, Display, TEXT("cine: %d clips"), CineClips.Num());
}

void ABlyskuchIslandController::CineBeginClip()
{
	FBlyskuchCineClip& C = CineClips[CineClip];
	for (FBlyskuchCineBolt& B : C.Bolts) B.bFired = false;
	if (Weather.IsValid())
	{
		Weather->SetTimeScale(C.TimeScale);
	}
	float Top = 0.f;
	if (!Weather.IsValid() || !Weather->GetFeatureStorm(CineStorm, Top, CineMotion))
	{
		CineStorm = FVector(0, 0, 150000);
		UE_LOG(LogTemp, Warning, TEXT("cine: no storm"));
	}
	auto Ground = [this](double X, double Y)
	{
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(X, Y, 900000.0), FVector(X, Y, -50000.0), ECC_WorldStatic))
		{
			return float(FMath::Max(Hit.ImpactPoint.Z, 0.0));
		}
		return 0.f;
	};
	const TArray<float>& P = C.P;
	auto Arg = [&P](int32 i) { return P.IsValidIndex(i) ? P[i] : 0.f; };
	UE_LOG(LogTemp, Display, TEXT("cine: clip %s (%s, %.1f s), storm at %.1f, %.1f km"), *C.Name, *C.Type, C.Seconds, CineStorm.X / 1e5, CineStorm.Y / 1e5);

	if (C.Type == TEXT("storm"))
	{
		for (int32 k = 0; k < 2; ++k)
		{
			const float B = FMath::DegreesToRadians(Arg(2 + k));
			const float D = Arg(k) * 100000.f;
			(k == 0 ? CineGround0 : CineGround1) = Ground(CineStorm.X + FMath::Sin(B) * D, CineStorm.Y - FMath::Cos(B) * D);
		}
		FVector L;
		FRotator R;
		CineCamera(0.f, 0.f, L, R);
		ShotView(L, R);
	}
	else if (C.Type == TEXT("fly"))
	{
		CineGround0 = Ground(Arg(0) * 100.f, Arg(1) * 100.f);
		CineGround1 = Ground(Arg(5) * 100.f, Arg(6) * 100.f);
		FVector L;
		FRotator R;
		CineCamera(0.f, 0.f, L, R);
		ShotView(L, R);
	}
	else if (C.Type == TEXT("drive"))
	{
		const float B = FMath::DegreesToRadians(Arg(1));
		const float D = Arg(0) * 100000.f;
		FVector Start = FindCountryStart(FVector(CineStorm.X + FMath::Sin(B) * D, CineStorm.Y - FMath::Cos(B) * D, 0.0), CineStorm);
		PlayShot(Start, 1, 0.f, 0.f, -1);
		const float Kmh = P.IsValidIndex(10) ? P[10] : 80.f;
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, Kmh]()
		{
			// towards the storm; if its roads are not connected to ours, a point part of the way there
			const FVector From = Car.IsValid() ? Car->GetActorLocation() : FVector::ZeroVector;
			for (float F : { 1.f, 0.8f, 0.6f, 0.45f, 0.3f })
			{
				const FVector To = FMath::Lerp(From, FVector(CineStorm.X, CineStorm.Y, 0.0), F);
				SetRouteTo(FVector(To.X, To.Y, 0.0), TEXT("Storm"));
				if (Route.bActive && Route.Points.Num() > 20) break;
			}
			if (Car.IsValid() && Route.bActive)
			{
				Car->SetAutopilot(RouteLanePoints(), Kmh / 0.036f);
			}
			UE_LOG(LogTemp, Display, TEXT("cine: route to the storm %s (%d points)"), Route.bActive ? TEXT("ok") : TEXT("FAILED"), Route.Points.Num());
		}), 1.0f, false);
		CineYaw = Car.IsValid() ? Car->GetActorRotation().Yaw : 0.f;
	}
	else if (C.Type == TEXT("jack"))
	{
		// Jack on foot next to his car: storm-relative country road (mode 0) or the road spot nearest X,Y km (mode 1)
		FVector Start;
		if (Arg(0) == 0.f)
		{
			const float B = FMath::DegreesToRadians(Arg(2));
			Start = FindCountryStart(FVector(CineStorm.X + FMath::Sin(B) * Arg(1) * 100000.f, CineStorm.Y - FMath::Cos(B) * Arg(1) * 100000.f, 0.0), CineStorm);
		}
		else
		{
			Start = FVector(Arg(1) * 100000.f, Arg(2) * 100000.f, 0.0);
		}
		PlayShot(Start, 0, 0.f, 0.f, -2);
		const float Face = Arg(12);
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this, Face]()
		{
			if (!Jack.IsValid()) return;
			const FVector J = Jack->GetActorLocation();
			CineYaw = FMath::RadiansToDegrees(FMath::Atan2(CineStorm.Y - J.Y, CineStorm.X - J.X));
			Jack->SetActorRotation(FRotator(0.f, CineYaw + Face, 0.f));
		}), 1.5f, false);
		CineYaw = 0.f;
	}
}

bool ABlyskuchIslandController::CineCamera(float T, float Dt, FVector& OutLoc, FRotator& OutRot)
{
	const FBlyskuchCineClip& C = CineClips[CineClip];
	const float A = FMath::Clamp(T / FMath::Max(C.Seconds, 0.01f), 0.f, 1.f);
	const TArray<float>& P = C.P;
	auto Arg = [&P](int32 i) { return P.IsValidIndex(i) ? P[i] : 0.f; };
	auto Lerp = [&](int32 i0, int32 i1) { return FMath::Lerp(Arg(i0), Arg(i1), A); };

	if (C.Type == TEXT("storm"))
	{
		const float D = Lerp(0, 1) * 100000.f;
		const float B = FMath::DegreesToRadians(Lerp(2, 3));
		const float H = Lerp(4, 5) * 100.f + FMath::Lerp(CineGround0, CineGround1, A);
		OutLoc = FVector(CineStorm.X + FMath::Sin(B) * D, CineStorm.Y - FMath::Cos(B) * D, H);
		const FVector Look(CineStorm.X, CineStorm.Y, Lerp(6, 7) * 100.f);
		OutRot = (Look - OutLoc).Rotation();
		return true;
	}
	if (C.Type == TEXT("fly"))
	{
		OutLoc = FVector(Lerp(0, 5) * 100.f, Lerp(1, 6) * 100.f, Lerp(2, 7) * 100.f + FMath::Lerp(CineGround0, CineGround1, A));
		OutRot = FRotator(Lerp(3, 8), Lerp(4, 9), 0.f);
		return true;
	}
	if (C.Type == TEXT("jack") && Jack.IsValid())
	{
		// camera and look-at in the frame facing the storm from Jack (m): fwd, side, up
		const FRotator Y(0.f, CineYaw, 0.f);
		const FVector Base = Jack->GetActorLocation();
		OutLoc = Base + Y.RotateVector(FVector(Arg(3), Arg(4), Arg(5)) * 100.f);
		const FVector Look = Base + Y.RotateVector(FVector(Arg(6), Arg(7), Arg(8)) * 100.f);
		OutRot = (Look - OutLoc).Rotation();
		OutRot.Roll = Arg(9);
		return true;
	}
	if (C.Type == TEXT("drive") && Car.IsValid())
	{
		const float CarYaw = Car->GetActorRotation().Yaw;
		CineYaw += FMath::FindDeltaAngleDegrees(CineYaw, CarYaw) * FMath::Min(1.f, Dt * 1.6f);
		const FRotator Y(0.f, CineYaw, 0.f);
		const FVector Base = Car->GetActorLocation();
		OutLoc = Base + Y.RotateVector(FVector(Lerp(2, 5), Lerp(3, 6), Lerp(4, 7)) * 100.f);
		const FVector Look = Base + Y.RotateVector(FVector(Arg(8), 0.f, Arg(9)) * 100.f);
		OutRot = (Look - OutLoc).Rotation();
		return true;
	}
	return false;
}

void ABlyskuchIslandController::CineTick(float Dt)
{
	if (CineClip < 0 || CineClip >= CineClips.Num())
	{
		return;
	}
	FBlyskuchCineClip& C = CineClips[CineClip];
	if (CineFrame == NeedBegin)
	{
		CineBeginClip();
		CineFrame = -C.Warmup;
		return;
	}
	++CineFrame;
	const float T = FMath::Max(CineFrame, 0) / CineFps;

	FVector L;
	FRotator R;
	if (CineCam.IsValid() && CineCamera(T, Dt, L, R))
	{
		CineCam->SetActorLocationAndRotation(L, R);
		if (UCameraComponent* CC = CineCam->GetCameraComponent())
		{
			CC->SetFieldOfView(C.Fov);
		}
		if (GetViewTarget() != CineCam.Get())
		{
			SetViewTarget(CineCam.Get());
		}
	}

	if (CineFrame < 0)
	{
		return;
	}
	for (FBlyskuchCineBolt& B : C.Bolts)
	{
		if (!B.bFired && T >= B.T && Weather.IsValid())
		{
			B.bFired = true;
			const FVector Fwd = R.Vector().GetSafeNormal2D();
			const FVector Right(-Fwd.Y, Fwd.X, 0.0);
			Weather->ForceBoltAt(L + Fwd * B.Ahead * 100.f + Right * B.Side * 100.f);
		}
	}
	const int32 Frames = FMath::RoundToInt(C.Seconds * CineFps);
	if (CineFrame < Frames)
	{
		FScreenshotRequest::RequestScreenshot(CineDir / C.Name / FString::Printf(TEXT("f_%04d.png"), CineFrame), false, false);
		return;
	}
	UE_LOG(LogTemp, Display, TEXT("cine: clip %s done, %d frames"), *C.Name, Frames);
	++CineClip;
	CineFrame = NeedBegin;
	if (CineClip >= CineClips.Num())
	{
		FApp::SetUseFixedTimeStep(false);
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateWeakLambda(this, [this]() { QuitGame(); }), 1.f, false);
	}
}

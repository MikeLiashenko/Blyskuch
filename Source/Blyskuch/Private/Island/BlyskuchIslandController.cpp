#include "Island/BlyskuchIslandController.h"

#include "Island/BlyskuchFlyPawn.h"
#include "City/BlyskuchBuildings.h"
#include "City/BlyskuchCity.h"
#include "Character/BlyskuchCrowd.h"
#include "Character/BlyskuchJack.h"
#include "Vehicle/BlyskuchCar.h"
#include "World/BlyskuchForest.h"
#include "City/BlyskuchInterior.h"
#include "Weather/BlyskuchWeather.h"
#include "UI/SBlyskuchIslandHUD.h"
#include "UI/SBlyskuchLoading.h"

#include "Engine/DirectionalLight.h"
#include "Engine/SceneCapture2D.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/TextureRenderTarget2D.h"
#include "TextureResource.h"
#include "ImageUtils.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "EngineUtils.h"
#include "Framework/Application/SlateApplication.h"
#include "Components/LightComponent.h"
#include "HighResScreenshot.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UnrealClient.h"
#include "Misc/Paths.h"
#include "Misc/FileHelper.h"
#if WITH_EDITOR
#include "TextureCompiler.h"
#endif

namespace
{
	struct FPlaceDef
	{
		const TCHAR* Name;
		float X, Y, Z;
	};
	const FPlaceDef PlaceDefs[] = {
#include "Island/IslandPlaces.inl"
	};

	const TCHAR* UISoundNames[] = { TEXT("S_UI_Hover"), TEXT("S_UI_Tab"), TEXT("S_UI_Select"), TEXT("S_UI_Back") };
}

ABlyskuchIslandController::ABlyskuchIslandController()
{
	bShowMouseCursor = false;
	bShouldPerformFullTickWhenPaused = true;
}

float ABlyskuchIslandController::GetLoadingAlpha() const
{
	if (!bShowLoading) return 0.f;
	return LoadingDoneAt < 0.f ? 1.f : 1.f - FMath::Clamp((GameTime - LoadingDoneAt) / 1.2f, 0.f, 1.f);
}

ABlyskuchFlyPawn* ABlyskuchIslandController::GetFlyPawn() const
{
	return Cast<ABlyskuchFlyPawn>(GetPawn());
}

void ABlyskuchIslandController::BeginPlay()
{
	Super::BeginPlay();
	if (!IsLocalController())
	{
		return;
	}

	for (const FPlaceDef& P : PlaceDefs)
	{
		Places.Add({ P.Name, FVector(P.X, P.Y, P.Z) });
	}

	MapTexture = LoadObject<UTexture2D>(nullptr, TEXT("/Game/World/Textures/T_WorldMap.T_WorldMap"));
#if WITH_EDITOR
	if (MapTexture)
	{
		FTextureCompilingManager::Get().FinishCompilation({ MapTexture });
	}
#endif
	if (MapTexture)
	{
		UE_LOG(LogTemp, Display, TEXT("map texture %d x %d, %d mips"), MapTexture->GetSizeX(), MapTexture->GetSizeY(), MapTexture->GetNumMips());
	}
	for (const TCHAR* N : UISoundNames)
	{
		UISounds.Add(LoadObject<USoundBase>(nullptr, *FString::Printf(TEXT("/Game/Audio/%s.%s"), N, N)));
	}
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		Sun = *It;
		break;
	}
	// -BlyskuchSunPitch=<elevation deg> -BlyskuchSunYaw=<deg>: time of day for shots
	float SunElev = 0.f, SunYaw = 0.f;
	if (Sun.IsValid() && FParse::Value(FCommandLine::Get(), TEXT("BlyskuchSunPitch="), SunElev))
	{
		FRotator R = Sun->GetActorRotation();
		R.Pitch = -SunElev;
		if (FParse::Value(FCommandLine::Get(), TEXT("BlyskuchSunYaw="), SunYaw)) R.Yaw = SunYaw;
		Sun->SetActorRotation(R);
	}

	// the 64 km world streams its city around the camera
	if (GetWorld()->GetMapName().Contains(TEXT("World")) && !FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoCity")))
	{
		City = GetWorld()->SpawnActor<ABlyskuchCity>(FVector::ZeroVector, FRotator::ZeroRotator);
	}
	// forests and countryside trees (Content/WorldData/Forest.bin)
	if (GetWorld()->GetMapName().Contains(TEXT("World")) && !FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoForest")))
	{
		Forest = GetWorld()->SpawnActor<ABlyskuchForest>(FVector::ZeroVector, FRotator::ZeroRotator);
	}
	if (GetWorld()->GetMapName().Contains(TEXT("World")) && !FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoWeather")))
	{
		Weather = GetWorld()->SpawnActor<ABlyskuchWeather>(FVector::ZeroVector, FRotator::ZeroRotator);
	}

	FString CineArg;
	bShowLoading = !(FParse::Param(FCommandLine::Get(), TEXT("BlyskuchShots")) || FParse::Param(FCommandLine::Get(), TEXT("BlyskuchMapRender"))
		|| FParse::Value(FCommandLine::Get(), TEXT("BlyskuchCine="), CineArg)) && GetWorld()->GetMapName().Contains(TEXT("World"));
	TSharedPtr<FBlyskuchLoadingArt> LoadArt;
	if (bShowLoading)
	{
		LoadArt = MakeShared<FBlyskuchLoadingArt>();
		auto Brush = [](FSlateBrush& B, UTexture2D* Tex)
		{
			B = FSlateBrush();
			B.DrawAs = ESlateBrushDrawType::Image;
			B.SetResourceObject(Tex);
			B.ImageSize = FVector2f(Tex->GetSizeX(), Tex->GetSizeY());
		};
		for (int32 i = 1; i <= 5; ++i)
		{
			const FString N = FString::Printf(TEXT("T_Load_%02d"), i);
			if (UTexture2D* Tex = LoadObject<UTexture2D>(nullptr, *FString::Printf(TEXT("/Game/UI/Textures/%s.%s"), *N, *N)))
			{
				LoadingTextures.Add(Tex);
				Brush(LoadArt->Slides.AddDefaulted_GetRef(), Tex);
			}
		}
		if (UTexture2D* Logo = LoadObject<UTexture2D>(nullptr, TEXT("/Game/UI/Textures/T_BlyskuchLogo.T_BlyskuchLogo")))
		{
			LoadingTextures.Add(Logo);
			Brush(LoadArt->Logo, Logo);
		}
	}
	HUD = SNew(SBlyskuchIslandHUD).Owner(this).MapTexture(MapTexture.Get()).LoadingArt(LoadArt);
	if (UGameViewportClient* VP = GetWorld()->GetGameViewport())
	{
		VP->AddViewportWidgetContent(HUD.ToSharedRef(), 10);
	}
	// The pawn is possessed after BeginPlay: start on the next tick - Jack at his home in Pine Cove, or (tools,
	// verification shots) the free camera with a view of downtown.
	FString CineFile;
	const bool bCine = FParse::Value(FCommandLine::Get(), TEXT("BlyskuchCine="), CineFile);
	const bool bTools = bCine || FParse::Param(FCommandLine::Get(), TEXT("BlyskuchShots")) || FParse::Param(FCommandLine::Get(), TEXT("BlyskuchMapRender"))
		|| FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoPlayer")) || !GetWorld()->GetMapName().Contains(TEXT("World"));
	GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this, [this, bTools]()
	{
		ApplyGameInput();
		if (!bTools && Places.Num() > 0)
		{
			SpawnPlayer(FVector::ZeroVector);   // at home
		}
		else if (Places.Num() > 0)
		{
			Mode = EBlyskuchPlayMode::Fly;
			TeleportToPlace(0);
		}
	}));

	if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchMapRender")))
	{
		FTimerHandle HM;
		GetWorldTimerManager().SetTimer(HM, FTimerDelegate::CreateWeakLambda(this, [this]() { StartMapRender(); }), 20.f, false);
	}
	else if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchShots")))
	{
		ScheduleAutoShots();
	}
	else if (bCine)
	{
		StartCine(CineFile);
	}
}

void ABlyskuchIslandController::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (HUD.IsValid())
	{
		if (UGameViewportClient* VP = GetWorld() ? GetWorld()->GetGameViewport() : nullptr)
		{
			VP->RemoveViewportWidgetContent(HUD.ToSharedRef());
		}
		HUD.Reset();
	}
	Super::EndPlay(EndPlayReason);
}

void ABlyskuchIslandController::ApplyGameInput()
{
	FInputModeGameOnly InputMode;
	InputMode.SetConsumeCaptureMouseDown(true);
	SetInputMode(InputMode);
	bShowMouseCursor = false;
	SetPawnInput(true);
	FSlateApplication::Get().SetAllUserFocusToGameViewport();
}

void ABlyskuchIslandController::ApplyUIInput()
{
	FInputModeGameAndUI InputMode;
	InputMode.SetWidgetToFocus(HUD);
	InputMode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	InputMode.SetHideCursorDuringCapture(false);
	SetInputMode(InputMode);
	bShowMouseCursor = true;
	SetPawnInput(false);
	if (HUD.IsValid())
	{
		FSlateApplication::Get().SetAllUserFocus(HUD, EFocusCause::SetDirectly);
	}
}

void ABlyskuchIslandController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	GameTime += DeltaTime;
	++PlayFrames;
	if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchLoadShot")))
	{
		// verification: the loading screen over the island, then the game once it has faded
		const FString Dir = FPaths::ProjectSavedDir() / TEXT("AutoShots");
		const float Prev = GameTime - DeltaTime;
		if (Prev < 1.5f && GameTime >= 1.5f) FScreenshotRequest::RequestScreenshot(Dir / TEXT("11_island_loading.png"), true, false);
		if (Prev < 9.f && GameTime >= 9.f) FScreenshotRequest::RequestScreenshot(Dir / TEXT("12_island_start.png"), true, false);
		if (Prev < 10.f && GameTime >= 10.f) QuitGame();
	}
	if (LoadingDoneAt < 0.f && PlayFrames > 90 && GameTime > 5.f)
	{
		LoadingDoneAt = GameTime;
	}
	UpdateRoute(DeltaTime);
	if (CineClips.Num() > 0)
	{
		CineTick(DeltaTime);
		return;
	}
	if (!HUD.IsValid() || HUD->HasOverlay())
	{
		return;
	}

	if (WasInputKeyJustPressed(EKeys::Escape) || WasInputKeyJustPressed(EKeys::Gamepad_Special_Right) || WasInputKeyJustPressed(EKeys::P))
	{
		OpenPause();
		return;
	}
	if (WasInputKeyJustPressed(EKeys::M) || WasInputKeyJustPressed(EKeys::Gamepad_Special_Left))
	{
		OpenMap();
		return;
	}
	// F8: free camera (debug) and back
	if (WasInputKeyJustPressed(EKeys::F8) && (Jack.IsValid() || Mode != EBlyskuchPlayMode::Fly))
	{
		ToggleFly();
	}
	if (Mode == EBlyskuchPlayMode::Fly)
	{
		if (WasInputKeyJustPressed(EKeys::Tab) || WasInputKeyJustPressed(EKeys::Gamepad_FaceButton_Top))
		{
			TeleportToPlace((LastTeleport + 1) % FMath::Max(1, Places.Num()));
		}
		const FKey Digits[] = { EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six, EKeys::Seven, EKeys::Eight, EKeys::Nine };
		for (int32 i = 0; i < 9; ++i)
		{
			if (WasInputKeyJustPressed(Digits[i]))
			{
				TeleportToPlace(i);
			}
		}
	}
	else if (WasInputKeyJustPressed(EKeys::E) || WasInputKeyJustPressed(EKeys::F) || WasInputKeyJustPressed(EKeys::Gamepad_FaceButton_Top))
	{
		// get in / out of the car
		if (Mode == EBlyskuchPlayMode::OnFoot) EnterCar();
		else ExitCar();
	}
	// weather debug: K = supercell 15 km ahead, L = lightning from the nearest storm
	if (Weather.IsValid() && PlayerCameraManager)
	{
		if (WasInputKeyJustPressed(EKeys::K))
		{
			const FVector Fwd = PlayerCameraManager->GetCameraRotation().Vector().GetSafeNormal2D();
			Weather->SpawnStorm(PlayerCameraManager->GetCameraLocation() + Fwd * 1500000.0, true);
		}
		if (WasInputKeyJustPressed(EKeys::L))
		{
			Weather->ForceBolt(PlayerCameraManager->GetCameraLocation());
		}
	}
	// R radar, G satellite
	if (Weather.IsValid())
	{
		if (WasInputKeyJustPressed(EKeys::R) || WasInputKeyJustPressed(EKeys::Gamepad_DPad_Up))
		{
			OpenWeather(int32(EBlyskuchProduct::Radar));
			return;
		}
		if (WasInputKeyJustPressed(EKeys::G) || WasInputKeyJustPressed(EKeys::Gamepad_DPad_Down))
		{
			OpenWeather(int32(EBlyskuchProduct::SatVis));
			return;
		}
		// [ ] time speed (the sun and the weather follow the game clock)
		if (WasInputKeyJustPressed(EKeys::RightBracket) || WasInputKeyJustPressed(EKeys::Gamepad_DPad_Right))
		{
			Weather->StepTimeScale(1);
			PlayUISound(0, 0.5f);
		}
		if (WasInputKeyJustPressed(EKeys::LeftBracket) || WasInputKeyJustPressed(EKeys::Gamepad_DPad_Left))
		{
			Weather->StepTimeScale(-1);
			PlayUISound(0, 0.5f);
		}
		return;
	}
	// no weather: [ ] move the sun, gamepad d-pad left/right.
	const float SunDir = (IsInputKeyDown(EKeys::RightBracket) || IsInputKeyDown(EKeys::Gamepad_DPad_Right) ? 1.f : 0.f)
		- (IsInputKeyDown(EKeys::LeftBracket) || IsInputKeyDown(EKeys::Gamepad_DPad_Left) ? 1.f : 0.f);
	if (SunDir != 0.f)
	{
		RotateSun(SunDir * 14.f * DeltaTime, SunDir * 9.f * DeltaTime);
	}
}

void ABlyskuchIslandController::OpenWeather(int32 Product, int32 Scale)
{
	if (HUD.IsValid() && Weather.IsValid())
	{
		PlayUISound(2, 0.7f);
		HUD->ShowWeather(Product, Scale);
		ApplyUIInput();
	}
}

void ABlyskuchIslandController::RotateSun(float DeltaPitch, float DeltaYaw)
{
	if (!Sun.IsValid())
	{
		return;
	}
	FRotator R = Sun->GetActorRotation();
	R.Pitch = FMath::Clamp(R.Pitch - DeltaPitch, -88.f, 6.f);
	R.Yaw += DeltaYaw;
	Sun->SetActorRotation(R);
}

float ABlyskuchIslandController::GetSunPitch() const
{
	return Sun.IsValid() ? -Sun->GetActorRotation().Pitch : 45.f;
}

int32 ABlyskuchIslandController::GetNearestPlace(const FVector& Location, float& OutDistance) const
{
	int32 Best = INDEX_NONE;
	OutDistance = TNumericLimits<float>::Max();
	for (int32 i = 0; i < Places.Num(); ++i)
	{
		const float D = FVector::Dist2D(Location, Places[i].Location);
		if (D < OutDistance)
		{
			OutDistance = D;
			Best = i;
		}
	}
	return Best;
}

void ABlyskuchIslandController::TeleportToPlace(int32 Index)
{
	if (!Places.IsValidIndex(Index))
	{
		return;
	}
	LastTeleport = Index;
	const FBlyskuchPlace& P = Places[Index];
	if (Mode != EBlyskuchPlayMode::Fly)
	{
		FastTravel(P.Location, P.Name);
		return;
	}
	// Look at the place from 650 m away (towards the island centre) and 230 m up.
	FVector2D Away = FVector2D(P.Location.X, P.Location.Y).GetSafeNormal();
	if (Away.IsNearlyZero())
	{
		Away = FVector2D(0, 1);
	}
	const FVector Cam = P.Location + FVector(Away.X, Away.Y, 0.f) * 65000.f + FVector(0, 0, 23000.f);
	const FVector Look = P.Location + FVector(0, 0, 3000.f);
	const FRotator Rot = (Look - Cam).Rotation();
	if (ABlyskuchFlyPawn* Fly = GetFlyPawn())
	{
		Fly->TeleportCamera(Cam, Rot);
	}
	if (HUD.IsValid())
	{
		HUD->OnTeleported(P.Name);
	}
}

void ABlyskuchIslandController::OpenMap()
{
	if (HUD.IsValid())
	{
		PlayUISound(2, 0.7f);
		HUD->ShowMap();
		ApplyUIInput();
	}
}

void ABlyskuchIslandController::OpenPause()
{
	if (HUD.IsValid())
	{
		PlayUISound(3, 0.7f);
		HUD->ShowPause();
		ApplyUIInput();
		SetPause(true);
	}
}

void ABlyskuchIslandController::CloseOverlays()
{
	SetPause(false);
	if (HUD.IsValid())
	{
		HUD->HideOverlays();
	}
	ApplyGameInput();
}

void ABlyskuchIslandController::ReturnToMainMenu()
{
	SetPause(false);
	UGameplayStatics::OpenLevel(this, FName(TEXT("/Game/Maps/MainMenu")), true, TEXT("SkipIntro"));
}

void ABlyskuchIslandController::QuitGame()
{
	UKismetSystemLibrary::QuitGame(this, this, EQuitPreference::Quit, false);
}

void ABlyskuchIslandController::PlayUISound(int32 Which, float Volume)
{
	if (UISounds.IsValidIndex(Which) && UISounds[Which])
	{
		UGameplayStatics::PlaySound2D(this, UISounds[Which], Volume);
	}
}

// --------------------------------------------------------------------------------------- auto shots
void ABlyskuchIslandController::ShotView(const FVector& Location, const FRotator& Rotation)
{
	if (Mode != EBlyskuchPlayMode::Fly && FlyPawn.IsValid())
	{
		ToggleFly();
	}
	if (ABlyskuchFlyPawn* Fly = GetFlyPawn())
	{
		Fly->TeleportCamera(Location, Rotation);
	}
	if (City.IsValid())
	{
		City->BuildAround(Location);
	}
	if (Forest.IsValid())
	{
		Forest->BuildAround(Location);
	}
	for (const TWeakObjectPtr<ABlyskuchInterior>& I : TestInteriors)
	{
		if (I.IsValid()) I->UpdateLights(Location);
	}
}

void ABlyskuchIslandController::ScheduleAutoShots()
{
	const FString Dir = FPaths::ProjectSavedDir() / TEXT("AutoShots");
	struct FShot
	{
		FVector Loc;
		FRotator Rot;
		const TCHAR* File;
		int32 Overlay; // 0 none, 1 map, 2 pause
		int32 Kind = 0;
		float Soak = 0.f;
	};
	auto PlaceLoc = [this](const TCHAR* Name) -> FVector
	{
		for (const FBlyskuchPlace& P : Places)
		{
			if (P.Name == Name) return P.Location;
		}
		return FVector::ZeroVector;
	};
	const FVector Down = PlaceLoc(TEXT("Blyskuch Downtown"));
	const FVector SBeach = PlaceLoc(TEXT("South Beach"));
	const FVector Ash = PlaceLoc(TEXT("Ash Mountains"));
	const FVector Ridge = PlaceLoc(TEXT("Storm Ridge"));
	const FVector Lagoon = PlaceLoc(TEXT("Blue Lagoon"));
	const FVector Valley = PlaceLoc(TEXT("Green Valley"));
	const FVector River = PlaceLoc(TEXT("Riverton"));
	const FVector Station = PlaceLoc(TEXT("Weather Station"));

	// Absolute camera positions (cm) on the 64 km world, heights picked from the terrain data.
	TArray<FShot> Shots = {
		{ FVector(2500000, 3500000, 800000), FRotator(-12, -126, 0), TEXT("world_01_overview.png"), 0 },
		{ FVector(-400000, -1200000, 37500), FRotator(4, -19, 0), TEXT("world_02_mount_ash.png"), 0 },
		{ FVector(950000, -1350000, 193000), FRotator(6, -67, 0), TEXT("world_03_alpine.png"), 0 },
		{ FVector(940000, 1600000, 35000), FRotator(-7, -90, 0), TEXT("world_04_storm_plains.png"), 0 },
		{ FVector(-1400000, 1800000, 120000), FRotator(-14, -49, 0), TEXT("world_05_lagoon.png"), 0 },
		{ Valley + FVector(0, 0, 250), FRotator(-3, -60, 0), TEXT("world_06_meadow_ground.png"), 0 },
		{ SBeach + FVector(120000, 0, 300), FRotator(-3, 175, 0), TEXT("world_07_beach.png"), 0 },
		{ FVector(-100000, 300000, 47700), FRotator(2, -46, 0), TEXT("world_08_storm_ridge.png"), 0 },
		{ FVector(-266000, -499000, 1260), FRotator(2, 0, 0), TEXT("world_10_downtown_street.png"), 0 },
		{ FVector(-360000, -360000, 36000), FRotator(-12, -55, 0), TEXT("world_11_downtown_aerial.png"), 0 },
		{ FVector(722300, 1045900, 1200), FRotator(-4, 49, 0), TEXT("world_12_river.png"), 0 },
		{ FVector(-118500, -673500, 1500), FRotator(-3, 64, 0), TEXT("world_13_highway.png"), 0 },
		{ FVector(2500000, 3500000, 800000), FRotator(-12, -126, 0), TEXT("world_09_map.png"), 1 },
	};
	(void)Down; (void)Ash; (void)Ridge; (void)Lagoon; (void)River; (void)Station;

	// -BlyskuchShotFile=<path>: replaces the list. Lines: "x y z pitch yaw file.png" (absolute cm) or
	// "@x y z pitch yaw file.png" (relative to the test origin), and "test X Y" = assemble one building
	// of every kit style in a row starting at X, Y (cm) on the ground.
	FString ShotFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("BlyskuchShotFile="), ShotFile))
	{
		TArray<FString> Lines;
		FFileHelper::LoadFileToStringArray(Lines, *ShotFile);
		Shots.Reset();
		TArray<TPair<FShot, bool>> Raw;
		for (const FString& L : Lines)
		{
			TArray<FString> T;
			L.TrimStartAndEnd().ParseIntoArrayWS(T);
			if (T.Num() == 3 && T[0] == TEXT("test"))
			{
				const FVector2D O(FCString::Atof(*T[1]), FCString::Atof(*T[2]));
				TestOrigin = FVector(O.X, O.Y, 0.0);
				// fly there first so the landscape streams in, then build
				FTimerHandle HA, HB;
				GetWorldTimerManager().SetTimer(HA, FTimerDelegate::CreateWeakLambda(this, [this, O]()
				{
					ShotView(FVector(O.X, O.Y, 60000.0), FRotator(-60, 0, 0));
				}), 3.f, false);
				GetWorldTimerManager().SetTimer(HB, FTimerDelegate::CreateWeakLambda(this, [this]() { SpawnBuildingTest(); }), 14.f, false);
			}
			else if (T.Num() >= 6 && T[0] == TEXT("storm"))
			{
				// storm <distance m> <bearing deg from the storm, 0 = north> <camera height above ground m> <look-at altitude m> file:
				// framed on the strongest storm when the shot is taken
				FShot S{ FVector(FCString::Atof(*T[1]), FCString::Atof(*T[2]), FCString::Atof(*T[3])),
					FRotator(FCString::Atof(*T[4]), 0, 0), nullptr, 12 };
				ShotNames.Add(T[5]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 5 && T[0] == TEXT("radar"))
			{
				// radar <product 0 radar|1 visible|2 infrared|3 analysis> <scale 0 80 km|1 640 km|2 3200 km> <time speed> file:
				// the weather screen over the overview camera
				FShot S{ FVector(2500000, 3500000, 800000), FRotator(-12, -126, 0), nullptr, 14 };
				S.Kind = FCString::Atoi(*T[1]) * 10 + FCString::Atoi(*T[2]);
				S.Soak = FCString::Atof(*T[3]);
				ShotNames.Add(T[4]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 3 && T[0] == TEXT("speed"))
			{
				// speed <x> file: no camera change, only the time speed from now on (and a screenshot)
				FShot S{ FVector::ZeroVector, FRotator::ZeroRotator, nullptr, 15 };
				S.Soak = FCString::Atof(*T[1]);
				ShotNames.Add(T[2]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 7 && T[0] == TEXT("map"))
			{
				// map X Y Z pitch yaw file: the camera there, with the island map screen open
				FShot S{ FVector(FCString::Atof(*T[1]), FCString::Atof(*T[2]), FCString::Atof(*T[3])),
					FRotator(FCString::Atof(*T[4]), FCString::Atof(*T[5]), 0), nullptr, 1 };
				ShotNames.Add(T[6]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 9 && T[0] == TEXT("core"))
			{
				// core <0 rain | 1 hail | 2 large drops | 3 light rain> X Y <height above ground m> pitch yaw <soak min> file:
				// the strongest storm is moved over X,Y (cm) when the shot is taken
				FShot S{ FVector(FCString::Atof(*T[2]), FCString::Atof(*T[3]), FCString::Atof(*T[4])),
					FRotator(FCString::Atof(*T[5]), FCString::Atof(*T[6]), 0), nullptr, 13 };
				S.Kind = FCString::Atoi(*T[1]);
				S.Soak = FCString::Atof(*T[7]);
				ShotNames.Add(T[8]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 7 && T[0] == TEXT("lot"))
			{
				// lot X Y Z pitch yaw file: inside the building nearest to X,Y, 2.5 m in from its centre
				// towards the street, Z above its ground, yaw relative to the street direction
				FShot S{ FVector(FCString::Atof(*T[1]), FCString::Atof(*T[2]), FCString::Atof(*T[3])),
					FRotator(FCString::Atof(*T[4]), FCString::Atof(*T[5]), 0), nullptr, 11 };
				ShotNames.Add(T[6]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 3 && T[0] == TEXT("top"))
			{
				// top <height m> file: free camera straight down over the player (checks where Jack and the car stand)
				FShot S{ FVector(0, 0, FCString::Atof(*T[1]) * 100.0), FRotator(-89.9f, 0, 0), nullptr, 17 };
				ShotNames.Add(T[2]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 3 && T[0] == TEXT("knock"))
			{
				// knock <speed km/h> file: the pedestrian nearest to Jack is hit by his car, camera 7 m off where they stood
				FShot S{ FVector::ZeroVector, FRotator::ZeroRotator, nullptr, 20 };
				S.Soak = FCString::Atof(*T[1]) / 0.036f;
				ShotNames.Add(T[2]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 4 && T[0] == TEXT("dent"))
			{
				// dent <speed km/h> <view yaw rel to the car> file: Jack's car (at home) hit at the front left corner,
				// then a camera 6 m from the car looking at it
				FShot S{ FVector::ZeroVector, FRotator(0, FCString::Atof(*T[2]), 0), nullptr, 19 };
				S.Soak = FCString::Atof(*T[1]) / 0.036f;
				ShotNames.Add(T[3]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 6 && T[0] == TEXT("home"))
			{
				// home BX BY <yaw rel> <pitch> file: Jack at his home (the hero lot, builder metres; 0 0 = the normal start)
				// facing the house's inward direction + yaw, the camera behind him
				FShot S{ FVector(FCString::Atof(*T[1]), FCString::Atof(*T[2]), 0.0), FRotator(FCString::Atof(*T[4]), FCString::Atof(*T[3]), 0), nullptr, 18 };
				ShotNames.Add(T[5]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 8 && T[0] == TEXT("play"))
			{
				// play X Y <0 on foot | 1 in the car | 2 driving along a route> <camera yaw rel> <camera pitch> <route place | -1> file:
				// Jack (and his car) at the road spot nearest to X,Y (0 0 = downtown)
				FShot S{ FVector(FCString::Atof(*T[1]), FCString::Atof(*T[2]), 0.0), FRotator(FCString::Atof(*T[5]), FCString::Atof(*T[4]), 0), nullptr, 16 };
				S.Kind = FCString::Atoi(*T[3]);
				S.Soak = FCString::Atof(*T[6]);
				ShotNames.Add(T[7]);
				Raw.Add({ S, false });
			}
			else if (T.Num() >= 6)
			{
				const bool bRel = T[0].StartsWith(TEXT("@"));
				FShot S{ FVector(FCString::Atof(*T[0].Replace(TEXT("@"), TEXT(""))), FCString::Atof(*T[1]), FCString::Atof(*T[2])),
					FRotator(FCString::Atof(*T[3]), FCString::Atof(*T[4]), 0), nullptr, 0 };
				ShotNames.Add(T[5]);
				Raw.Add({ S, bRel });
			}
		}
		for (int32 i = 0; i < Raw.Num(); ++i)
		{
			FShot S = Raw[i].Key;
			S.File = *ShotNames[i];
			if (Raw[i].Value) S.Overlay = 10; // resolved against TestOrigin when taken
			if (S.Overlay == 11)
			{
				// resolve against the nearest lot now that the city is loaded
				FBlyskuchBuildingSpec B;
				if (City.IsValid() && City->FindNearestSpec(S.Loc, B))
				{
					const FRotator R(0.f, B.Yaw, 0.f);
					S.Loc = B.Center + R.RotateVector(FVector(250.f, 0.f, S.Loc.Z));
					S.Rot = FRotator(S.Rot.Pitch, B.Yaw + S.Rot.Yaw, 0.f);
					UE_LOG(LogTemp, Display, TEXT("lot shot %s: %s %s h=%.0f at %s"), *ShotNames[i], *B.Kind, *B.Style, B.Height, *S.Loc.ToString());
				}
				S.Overlay = 0;
			}
			Shots.Add(S);
		}
	}

	const float First = 25.f;
	const float Step = 7.f;
	for (int32 i = 0; i < Shots.Num(); ++i)
	{
		const FShot S = Shots[i];
		FTimerHandle H1, H2;
		GetWorldTimerManager().SetTimer(H1, FTimerDelegate::CreateWeakLambda(this, [this, S]()
		{
			CloseOverlays();
			if (S.Overlay == 14 || S.Overlay == 15)
			{
				if (Weather.IsValid())
				{
					Weather->SetTimeScale(S.Soak);
				}
				if (S.Overlay == 14)
				{
					ShotView(S.Loc, S.Rot);
					OpenWeather(S.Kind / 10, S.Kind % 10);
				}
			}
			else if (S.Overlay == 17)
			{
				const FVector P = GetPlayerLocation();
				ShotView(FVector(P.X, P.Y, P.Z + S.Loc.Z), FRotator(-89.9f, GetViewYaw(), 0.f));
			}
			else if (S.Overlay == 20)
			{
				FVector At;
				if (Crowd.IsValid() && Car.IsValid() && Crowd->DebugKnockNearest(Car.Get(), GetPlayerLocation(), S.Soak, At))
				{
					const FVector Dir = (At - Car->GetActorLocation()).GetSafeNormal2D();
					const FVector Cam = At + Dir * 900.f + FVector::CrossProduct(Dir, FVector::UpVector) * 500.f + FVector(0, 0, 220.f);
					ShotView(Cam, (At + Dir * 400.f - Cam).Rotation());
					UE_LOG(LogTemp, Display, TEXT("knock shot %s: pedestrian at %s"), S.File, *At.ToString());
					// follow the body: frame where it came to rest
					FTimerHandle HB;
					GetWorldTimerManager().SetTimer(HB, FTimerDelegate::CreateWeakLambda(this, [this, Dir]()
					{
						FVector B;
						if (Crowd.IsValid() && Crowd->DebugLastBody(B))
						{
							const FVector C = B - Dir * 450.f + FVector::CrossProduct(Dir, FVector::UpVector) * 300.f + FVector(0, 0, 220.f);
							ShotView(C, (B - C).Rotation());
							UE_LOG(LogTemp, Display, TEXT("knock shot: body now at %s"), *B.ToString());
						}
					}), 3.5f, false);
				}
				else
				{
					UE_LOG(LogTemp, Warning, TEXT("knock shot %s: nobody near"), S.File);
				}
			}
			else if (S.Overlay == 19)
			{
				if (!Jack.IsValid() || !Car.IsValid()) SpawnPlayer(FVector::ZeroVector);
				if (Car.IsValid())
				{
					if (S.Soak > 0.f)
					{
						Car->DebugHit(FVector(225.f, 55.f, 0.f), FVector(-1.f, -0.3f, 0.f).GetSafeNormal(), S.Soak);
						Car->DebugHit(FVector(60.f, 95.f, 10.f), FVector(-0.2f, -1.f, 0.f).GetSafeNormal(), S.Soak * 0.7f);
					}
					const FTransform CT = Car->GetActorTransform();
					const FVector At = CT.GetLocation();
					const FVector Cam = At + FRotator(0, CT.Rotator().Yaw + S.Rot.Yaw, 0).Vector() * 600.f + FVector(0, 0, 80.f);
					ShotView(Cam, (At - Cam).Rotation());
					UE_LOG(LogTemp, Display, TEXT("dent shot %s: damage %.2f"), S.File, Car->GetDamage());
				}
			}
			else if (S.Overlay == 18)
			{
				if (!Jack.IsValid() || !Car.IsValid()) SpawnPlayer(FVector::ZeroVector);
				if (Mode == EBlyskuchPlayMode::Fly) ToggleFly();
				if (Mode == EBlyskuchPlayMode::Driving) ExitCar();
				const float In = City.IsValid() ? City->HomeInwardYaw() : 0.f;
				FVector P;
				if (!S.Loc.IsNearlyZero() && City.IsValid() && Jack.IsValid() && City->HomePoint(S.Loc, P))
				{
					FHitResult Hit;
					FCollisionQueryParams Q(SCENE_QUERY_STAT(HomeShot), false, Jack.Get());
					// the garden path in front of the porch is open sky: its ground is the reference, then the floor at P is
					// looked for from 1.7 m above it (under the porch roof)
					FVector G;
					double Zg = P.Z;
					if (City->HomePoint(FVector(7.5, -5.2, 0.0), G)
						&& GetWorld()->LineTraceSingleByChannel(Hit, G + FVector(0, 0, 3000.f), G - FVector(0, 0, 3000.f), ECC_Visibility, Q)) Zg = Hit.ImpactPoint.Z;
					if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(P.X, P.Y, Zg + 170.0), FVector(P.X, P.Y, Zg - 1000.0), ECC_Visibility, Q)) P.Z = Hit.ImpactPoint.Z;
					Jack->PlaceAt(P, In + S.Rot.Yaw);
				}
				if (!S.Loc.IsNearlyZero() || S.Rot.Yaw != 0.f) SetControlRotation(FRotator(S.Rot.Pitch, In + S.Rot.Yaw, 0.f));
				UE_LOG(LogTemp, Display, TEXT("home shot %s: Jack at %s"), S.File, Jack.IsValid() ? *Jack->GetActorLocation().ToString() : TEXT("-"));
			}
			else if (S.Overlay == 16)
			{
				PlayShot(S.Loc, S.Kind, S.Rot.Yaw, S.Rot.Pitch, FMath::RoundToInt(S.Soak));
			}
			else if (S.Overlay == 13)
			{
				if (Weather.IsValid())
				{
					Weather->DebugCoreAt(FVector(S.Loc.X, S.Loc.Y, 0.0), S.Kind, S.Soak * 60.f);
				}
				FHitResult Hit;
				double Gz = 0.0;
				if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(S.Loc.X, S.Loc.Y, 900000.0), FVector(S.Loc.X, S.Loc.Y, -50000.0), ECC_WorldStatic))
				{
					Gz = FMath::Max(Hit.ImpactPoint.Z, 0.0);
				}
				ShotView(FVector(S.Loc.X, S.Loc.Y, Gz + S.Loc.Z * 100.0), S.Rot);
			}
			else if (S.Overlay == 12)
			{
				FVector Up;
				float Top;
				FVector2D Motion;
				if (Weather.IsValid() && Weather->GetFeatureStorm(Up, Top, Motion))
				{
					const float B = FMath::DegreesToRadians(S.Loc.Y);
					const FVector2D Cam2(Up.X + FMath::Sin(B) * S.Loc.X * 100.0, Up.Y - FMath::Cos(B) * S.Loc.X * 100.0);
					FHitResult Hit;
					double Gz = 0.0;
					if (GetWorld()->LineTraceSingleByChannel(Hit, FVector(Cam2.X, Cam2.Y, 900000.0), FVector(Cam2.X, Cam2.Y, -50000.0), ECC_WorldStatic))
					{
						Gz = FMath::Max(Hit.ImpactPoint.Z, 0.0);
					}
					const FVector CamLoc(Cam2.X, Cam2.Y, Gz + S.Loc.Z * 100.0);
					const FVector Look(Up.X, Up.Y, S.Rot.Pitch * 100.0);
					UE_LOG(LogTemp, Display, TEXT("storm shot: storm at %.1f,%.1f km top %.1f km, camera %s"), Up.X / 1e5, Up.Y / 1e5, Top / 1e5, *CamLoc.ToString());
					ShotView(CamLoc, (Look - CamLoc).Rotation());
				}
				else
				{
					UE_LOG(LogTemp, Warning, TEXT("storm shot: no storm"));
				}
			}
			else if (!(S.Overlay == 1 && S.Loc.IsNearlyZero()))
			ShotView(S.Overlay == 10 ? S.Loc + TestOrigin : S.Loc, S.Rot);
			if (S.Overlay == 1) OpenMap();
			if (S.Overlay == 2) { HUD->ShowPause(); ApplyUIInput(); }
		}), First + i * Step, false);
		GetWorldTimerManager().SetTimer(H2, FTimerDelegate::CreateWeakLambda(this, [Dir, S]()
		{
			FScreenshotRequest::RequestScreenshot(Dir / S.File, true, false);
		}), First + i * Step + Step - 0.6f, false);
	}
	FTimerHandle HQ;
	GetWorldTimerManager().SetTimer(HQ, FTimerDelegate::CreateWeakLambda(this, [this]() { QuitGame(); }), First + Shots.Num() * Step + 1.f, false);
}

void ABlyskuchIslandController::SpawnBuildingTest()
{
	UWorld* W = GetWorld();
	APawn* Me = GetPawn();
	auto Ground = [W, Me](double X, double Y) -> double
	{
		FHitResult Hit;
		FCollisionQueryParams Q;
		Q.AddIgnoredActor(Me);
		if (W->LineTraceSingleByChannel(Hit, FVector(X, Y, 900000.0), FVector(X, Y, -100000.0), ECC_WorldStatic, Q))
		{
			UE_LOG(LogTemp, Display, TEXT("bldg test ground hit %s / %s at %.0f"), *GetNameSafe(Hit.GetActor()),
				*GetNameSafe(Hit.GetComponent()), Hit.ImpactPoint.Z);
			return Hit.ImpactPoint.Z;
		}
		UE_LOG(LogTemp, Warning, TEXT("bldg test: no ground at %.0f %.0f"), X, Y);
		return 0.0;
	};
	TestOrigin.Z = Ground(TestOrigin.X, TestOrigin.Y);
	ABlyskuchBuildingCluster* C = W->SpawnActor<ABlyskuchBuildingCluster>(FVector(TestOrigin), FRotator::ZeroRotator);
	if (!C) return;
	const TArray<FString> Styles = ABlyskuchBuildingCluster::GetStyleNames();
	for (int32 i = 0; i < Styles.Num(); ++i)
	{
		// row along +X, fronts facing -Y (towards the camera line), alternating heights
		FBlyskuchBuildingSpec S;
		const double X = TestOrigin.X + i * 6000.0;
		const double Y = TestOrigin.Y;
		S.Center = FVector(X, Y, FMath::Min(Ground(X - 1500, Y - 1500), FMath::Min(Ground(X + 1500, Y + 1500), Ground(X, Y))));
		S.Yaw = -90.f;
		S.Width = 3200.f;
		S.Depth = 2400.f;
		S.Height = (i % 3 == 0) ? 6000.f : (i % 3 == 1 ? 2500.f : 4000.f);
		S.Style = Styles[i];
		S.Seed = 17 + i;
		const int32 N = C->AddBuilding(S);
		if (ABlyskuchInterior* I = W->SpawnActor<ABlyskuchInterior>(S.Center, FRotator::ZeroRotator))
		{
			I->Build(S);
			TestInteriors.Add(I);
		}
		UE_LOG(LogTemp, Display, TEXT("bldg test %s: %d pieces, height %.0f, ground %.0f"), *Styles[i], N, C->GetLastHeight(), S.Center.Z);
	}
}

// ============================================================================================ map render
// -BlyskuchMapRender: an orthographic top-down picture of the whole 64 km world, captured tile by tile from the running
// game (so it shows exactly what the player sees: landscape, roads, city, trees, sea), saved to Saved/MapRender/.
// -BlyskuchMapTiles=<n> (8) -BlyskuchMapTilePx=<px> (1024) -BlyskuchMapEV=<exposure bias> (0)
void ABlyskuchIslandController::StartMapRender()
{
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchMapTiles="), MapTiles);
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchMapTilePx="), MapPx);
	float EV = 0.f;
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchMapEV="), EV);
	MapTileCm = 2.0 * 3200000.0 / MapTiles;
	double AltKm = MapAltCm / 100000.0;
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchMapAltKm="), AltKm);
	MapAltCm = AltKm * 100000.0;
	FParse::Value(FCommandLine::Get(), TEXT("BlyskuchMapOnly="), MapOnly);

	const int32 Uncull = UncullAll();
	if (City.IsValid())
	{
		// every building of the tile in full detail, no interiors
		City->DetailRadius = MapTileCm * 0.75;
		City->InteriorRadius = 0.f;
	}

	MapRT = NewObject<UTextureRenderTarget2D>(this);
	MapRT->RenderTargetFormat = RTF_RGBA8;
	MapRT->ClearColor = FLinearColor::Black;
	MapRT->InitAutoFormat(MapPx, MapPx);
	MapRT->UpdateResourceImmediate(true);

	ASceneCapture2D* Cap = GetWorld()->SpawnActor<ASceneCapture2D>(FVector(0, 0, 900000), FRotator(-90, -90, 0));
	USceneCaptureComponent2D* C = Cap->GetCaptureComponent2D();
	// a very long lens from 150 km up: nearly orthographic (a 2 km peak at a tile corner leans by ~40 m) - the orthographic
	// scene capture renders black in this engine build
	C->ProjectionType = ECameraProjectionMode::Perspective;
	C->FOVAngle = 2.0 * FMath::RadiansToDegrees(FMath::Atan(MapTileCm * 0.5 / MapAltCm));
	C->TextureTarget = MapRT;
	C->CaptureSource = ESceneCaptureSource::SCS_FinalColorLDR;
	C->bCaptureEveryFrame = false;
	C->bCaptureOnMovement = false;
	C->ShowFlags.SetFog(false);
	C->ShowFlags.SetVolumetricFog(false);
	C->ShowFlags.SetCloud(false);
	C->ShowFlags.SetAtmosphere(false);
	C->ShowFlags.SetMotionBlur(false);
	C->ShowFlags.SetEyeAdaptation(false);
	C->PostProcessBlendWeight = 1.f;
	FPostProcessSettings& PP = C->PostProcessSettings;
	PP.bOverride_AutoExposureMethod = true;
	PP.AutoExposureMethod = AEM_Manual;
	PP.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
	PP.AutoExposureApplyPhysicalCameraExposure = false;
	PP.bOverride_AutoExposureBias = true;
	PP.AutoExposureBias = EV;
	PP.bOverride_VignetteIntensity = true;
	PP.VignetteIntensity = 0.f;
	PP.bOverride_BloomIntensity = true;
	PP.BloomIntensity = 0.f;
	MapCap = Cap;

	MapPixels.SetNumZeroed(MapPx * MapTiles * MapPx * MapTiles);
	UE_LOG(LogTemp, Display, TEXT("map render: %d x %d tiles of %.0f m at %d px, %d components uncull, EV %.1f"),
		MapTiles, MapTiles, MapTileCm / 100.0, MapPx, Uncull, EV);
	MapTileStep(MapOnly >= 0 ? MapOnly : 0);
}

int32 ABlyskuchIslandController::UncullAll()
{
	// draw everything regardless of distance: the capture looks from far above
	int32 Uncull = 0;
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		TInlineComponentArray<UPrimitiveComponent*> Prims(*It);
		for (UPrimitiveComponent* P : Prims)
		{
			bool bDirty = false;
			if (UInstancedStaticMeshComponent* I = Cast<UInstancedStaticMeshComponent>(P))
			{
				if (I->InstanceEndCullDistance > 0)
				{
					I->SetCullDistances(0, 0);
					bDirty = true;
				}
			}
			if (P->LDMaxDrawDistance > 0.f)
			{
				P->LDMaxDrawDistance = 0.f;
				P->SetCachedMaxDrawDistance(0.f);
				bDirty = true;
			}
			if (bDirty)
			{
				P->MarkRenderStateDirty();
				++Uncull;
			}
		}
	}

	return Uncull;
}

void ABlyskuchIslandController::MapTileStep(int32 Tile)
{
	if (Tile >= MapTiles * MapTiles || (MapOnly >= 0 && Tile != MapOnly))
	{
		const int32 W = MapPx * MapTiles;
		for (FColor& P : MapPixels) P.A = 255;
		TArray64<uint8> Png;
		FImageUtils::PNGCompressImageArray(W, W, TArrayView64<const FColor>(MapPixels.GetData(), MapPixels.Num()), Png);
		const FString Out = FPaths::ProjectSavedDir() / TEXT("MapRender/WorldMap_full.png");
		FFileHelper::SaveArrayToFile(Png, *Out);
		UE_LOG(LogTemp, Display, TEXT("map render: saved %s (%d px)"), *Out, W);
		QuitGame();
		return;
	}
	const int32 i = Tile % MapTiles, j = Tile / MapTiles;
	const FVector Ctr(-3200000.0 + (i + 0.5) * MapTileCm, -3200000.0 + (j + 0.5) * MapTileCm, 0.0);
	// bring the streaming (city detail, landscape, Nanite pages) to this tile first
	ShotView(Ctr + FVector(0, 0, 350000.0), FRotator(-89.9f, -90.f, 0.f));
	if (MapCap.IsValid())
	{
		MapCap->SetActorLocation(Ctr + FVector(0, 0, MapAltCm));
	}
	FTimerHandle H1, H2;
	GetWorldTimerManager().SetTimer(H1, FTimerDelegate::CreateWeakLambda(this, [this]()
	{
		UncullAll();   // the city cells built for this tile
		if (MapCap.IsValid()) MapCap->GetCaptureComponent2D()->CaptureScene();   // warm-up: streaming requests for this view
	}), 4.0f, false);
	GetWorldTimerManager().SetTimer(H2, FTimerDelegate::CreateWeakLambda(this, [this, Tile, i, j]()
	{
		if (MapCap.IsValid() && MapRT)
		{
			MapCap->GetCaptureComponent2D()->CaptureScene();
			TArray<FColor> Px;
			if (FTextureRenderTargetResource* Res = MapRT->GameThread_GetRenderTargetResource())
			{
				Res->ReadPixels(Px);
			}
			const int32 W = MapPx * MapTiles;
			if (Px.Num() == MapPx * MapPx)
			{
				for (int32 v = 0; v < MapPx; ++v)
				{
					FMemory::Memcpy(&MapPixels[(j * MapPx + v) * W + i * MapPx], &Px[v * MapPx], MapPx * sizeof(FColor));
				}
			}
			UE_LOG(LogTemp, Display, TEXT("map render: tile %d/%d (%d,%d) %d px"), Tile + 1, MapTiles * MapTiles, i, j, Px.Num());
		}
		MapTileStep(Tile + 1);
	}), 8.0f, false);
}

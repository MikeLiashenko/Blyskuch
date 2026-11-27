#include "Menu/BlyskuchMenuController.h"
#include "GameFramework/GameModeBase.h"

#include "Components/AudioComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/Texture2D.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "Sound/SoundBase.h"
#include "TimerManager.h"
#include "UnrealClient.h"
#include "UI/BlyskuchPaint.h"
#include "UI/SBlyskuchFrontEnd.h"
#include "UI/SBlyskuchMainMenu.h"
#include "UI/SBlyskuchLoading.h"
#include "MoviePlayer.h"
#include "MediaPlayer.h"
#include "MediaTexture.h"
#include "FileMediaSource.h"
#include "Misc/Paths.h"

#if WITH_EDITOR
#include "TextureCompiler.h"
#endif

namespace
{
	const TCHAR* SfxNames[] = {
		TEXT("S_UI_Hover"), TEXT("S_UI_Tab"), TEXT("S_UI_Select"), TEXT("S_UI_Back"),
		TEXT("S_ThunderStrike"), TEXT("S_ThunderDistant_01"), TEXT("S_ThunderDistant_02"),
		TEXT("S_ElectricCrackle"), TEXT("S_LogoHit"),
	};
	static_assert(UE_ARRAY_COUNT(SfxNames) == int32(EBlyskuchSfx::Count), "SfxNames must match EBlyskuchSfx");

	FString AudioPath(const TCHAR* Name)
	{
		return FString::Printf(TEXT("/Game/Audio/%s.%s"), Name, Name);
	}
}

ABlyskuchMenuController::ABlyskuchMenuController()
{
	bShowMouseCursor = false;
	bEnableClickEvents = false;
	bEnableMouseOverEvents = false;
}

UTexture2D* ABlyskuchMenuController::LoadUITexture(const TCHAR* Name)
{
	const FString Path = FString::Printf(TEXT("/Game/UI/Textures/%s.%s"), Name, Name);
	UTexture2D* Tex = LoadObject<UTexture2D>(nullptr, *Path);
	if (!Tex)
	{
		UE_LOG(LogTemp, Warning, TEXT("Blyskuch: missing UI texture %s"), *Path);
		return nullptr;
	}
#if WITH_EDITOR
	// In the editor textures compile asynchronously; wait so the intro never shows placeholders.
	FTextureCompilingManager::Get().FinishCompilation({ Tex });
#endif
	LoadedTextures.Add(Tex);
	return Tex;
}

static void MakeBrush(FSlateBrush& Brush, UTexture2D* Tex)
{
	Brush = FSlateBrush();
	Brush.DrawAs = ESlateBrushDrawType::Image;
	if (Tex)
	{
		Brush.SetResourceObject(Tex);
		// Imported size is valid even while platform data is still being built.
		const FIntPoint Imported = Tex->GetImportedSize();
		Brush.ImageSize = Imported.X > 0 ? FVector2f(Imported.X, Imported.Y) : FVector2f(Tex->GetSizeX(), Tex->GetSizeY());
	}
	else
	{
		Brush.ImageSize = FVector2f(16, 16);
	}
}

UAudioComponent* ABlyskuchMenuController::MakeLoop(const TCHAR* SoundName)
{
	USoundBase* Sound = LoadObject<USoundBase>(nullptr, *AudioPath(SoundName));
	if (!Sound)
	{
		UE_LOG(LogTemp, Warning, TEXT("Blyskuch: missing loop %s"), SoundName);
		return nullptr;
	}
	UAudioComponent* Comp = UGameplayStatics::SpawnSound2D(this, Sound, 1.f, 1.f, 0.f, nullptr, false, false);
	if (Comp)
	{
		Comp->bIsUISound = true;
		Comp->SetVolumeMultiplier(0.001f);
	}
	return Comp;
}

void ABlyskuchMenuController::BeginPlay()
{
	Super::BeginPlay();
	if (!IsLocalController())
	{
		return;
	}

	Assets = MakeShared<FBlyskuchUIAssets>();
	MakeBrush(Assets->XColliderLogo, LoadUITexture(TEXT("T_XColliderLogo")));
	MakeBrush(Assets->GameLogo, LoadUITexture(TEXT("T_BlyskuchLogo")));
	MakeBrush(Assets->SkyDark, LoadUITexture(TEXT("T_IntroSky_Dark")));
	MakeBrush(Assets->SkyLit, LoadUITexture(TEXT("T_IntroSky_Lit")));
	MakeBrush(Assets->Glow, LoadUITexture(TEXT("T_Glow")));
	MakeBrush(Assets->GradientDown, LoadUITexture(TEXT("T_GradientDown")));
	MakeBrush(Assets->BlurBolts[0], LoadUITexture(TEXT("T_BlurBolt_1")));
	MakeBrush(Assets->BlurBolts[1], LoadUITexture(TEXT("T_BlurBolt_2")));
	MakeBrush(Assets->BlurBolts[2], LoadUITexture(TEXT("T_BlurBolt_3")));
	MakeBrush(Assets->Art[FBlyskuchUIAssets::ArtLobby], LoadUITexture(TEXT("T_Art_Lobby")));
	MakeBrush(Assets->Art[FBlyskuchUIAssets::ArtStory], LoadUITexture(TEXT("T_Art_Story")));
	MakeBrush(Assets->Art[FBlyskuchUIAssets::ArtMultiplayer], LoadUITexture(TEXT("T_Art_Multiplayer")));
	MakeBrush(Assets->Art[FBlyskuchUIAssets::ArtMap], LoadUITexture(TEXT("T_Art_Map")));
	// loading screens: kept alive (rooted) through the map change, the island shows them until it has streamed in
	Assets->LoadingArt = MakeShared<FBlyskuchLoadingArt>();
	for (int32 i = 1; i <= 5; ++i)
	{
		if (UTexture2D* Tex = LoadUITexture(*FString::Printf(TEXT("T_Load_%02d"), i)))
		{
			Tex->AddToRoot();
			MakeBrush(Assets->LoadingArt->Slides.AddDefaulted_GetRef(), Tex);
		}
	}
	Assets->LoadingArt->Logo = Assets->GameLogo;
	if (UObject* LogoTex = Assets->GameLogo.GetResourceObject())
	{
		LogoTex->AddToRoot();
	}

	Sfx.SetNum(int32(EBlyskuchSfx::Count));
	for (int32 i = 0; i < int32(EBlyskuchSfx::Count); ++i)
	{
		Sfx[i] = LoadObject<USoundBase>(nullptr, *AudioPath(SfxNames[i]));
	}
	RainLoop = MakeLoop(TEXT("S_RainLoop"));
	MusicLoop = MakeLoop(TEXT("S_MenuMusic"));
	IntroScoreSound = LoadObject<USoundBase>(nullptr, *AudioPath(TEXT("S_IntroScore")));

	// Coming back from the island (?SkipIntro) goes straight to the menu.
	const bool bSkipIntro = FParse::Param(FCommandLine::Get(), TEXT("BlyskuchSkipIntro"))
		|| UGameplayStatics::HasOption(GetWorld()->GetAuthGameMode() ? GetWorld()->GetAuthGameMode()->OptionsString : FString(), TEXT("SkipIntro"));

	// The intro film (Tools/intro): a loose mp4 staged next to the content, played by the Media Framework.
	const FString MoviePath = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("Movies/Intro.mp4"));
	if (!bSkipIntro && FPaths::FileExists(MoviePath) && !FParse::Param(FCommandLine::Get(), TEXT("BlyskuchNoMovie")))
	{
		IntroPlayer = NewObject<UMediaPlayer>(this);
		IntroPlayer->PlayOnOpen = true;
		IntroPlayer->SetLooping(false);
		IntroTexture = NewObject<UMediaTexture>(this);
		IntroTexture->AutoClear = true;
		IntroTexture->ClearColor = FLinearColor::Black;
		IntroTexture->SetMediaPlayer(IntroPlayer);
		IntroTexture->UpdateResource();
		IntroSource = NewObject<UFileMediaSource>(this);
		IntroSource->SetFilePath(MoviePath);
		if (IntroPlayer->OpenSource(IntroSource))
		{
			Assets->IntroMovie = FSlateBrush();
			Assets->IntroMovie.DrawAs = ESlateBrushDrawType::Image;
			Assets->IntroMovie.SetResourceObject(IntroTexture);
			Assets->IntroMovie.ImageSize = FVector2f(1920.f, 1080.f);
			Assets->bIntroMovie = true;
		}
		else
		{
			UE_LOG(LogTemp, Warning, TEXT("Blyskuch: cannot open %s"), *MoviePath);
		}
	}
	FrontEnd = SNew(SBlyskuchFrontEnd)
		.Assets(Assets)
		.Owner(this)
		.SkipIntro(bSkipIntro);

	if (UGameViewportClient* Viewport = GetWorld()->GetGameViewport())
	{
		Viewport->AddViewportWidgetContent(FrontEnd.ToSharedRef(), 100);
	}
	SetMenuCursorVisible(bSkipIntro);
	FocusFrontEnd();

	if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchShots")))
	{
		ScheduleAutoShots();
	}
}

void ABlyskuchMenuController::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (FrontEnd.IsValid())
	{
		if (UWorld* World = GetWorld())
		{
			if (UGameViewportClient* Viewport = World->GetGameViewport())
			{
				Viewport->RemoveViewportWidgetContent(FrontEnd.ToSharedRef());
			}
		}
		FrontEnd.Reset();
	}
	Super::EndPlay(EndPlayReason);
}

void ABlyskuchMenuController::FocusFrontEnd()
{
	if (!FrontEnd.IsValid())
	{
		return;
	}
	FInputModeUIOnly Mode;
	Mode.SetWidgetToFocus(FrontEnd->GetFocusTarget());
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(Mode);
}

void ABlyskuchMenuController::SetMenuCursorVisible(bool bVisible)
{
	bShowMouseCursor = bVisible;
	if (bVisible)
	{
		FocusFrontEnd();
	}
}

void ABlyskuchMenuController::PlaySfx(EBlyskuchSfx Which, float Volume, float Pitch)
{
	const int32 Index = int32(Which);
	if (Sfx.IsValidIndex(Index) && Sfx[Index])
	{
		UGameplayStatics::PlaySound2D(this, Sfx[Index], Volume, Pitch);
	}
}

static void FadeLoop(UAudioComponent* Comp, float Volume, float FadeSeconds)
{
	if (!Comp)
	{
		return;
	}
	if (!Comp->IsPlaying())
	{
		Comp->SetVolumeMultiplier(1.f);
		Comp->FadeIn(FMath::Max(FadeSeconds, 0.01f), FMath::Max(Volume, 0.001f));
	}
	else
	{
		Comp->AdjustVolume(FMath::Max(FadeSeconds, 0.01f), FMath::Max(Volume, 0.001f));
	}
}

void ABlyskuchMenuController::SetRainVolume(float Volume, float FadeSeconds)
{
	FadeLoop(RainLoop, Volume, FadeSeconds);
}

void ABlyskuchMenuController::SetMusicVolume(float Volume, float FadeSeconds)
{
	FadeLoop(MusicLoop, Volume, FadeSeconds);
}

bool ABlyskuchMenuController::IsIntroMoviePlaying() const
{
	return IntroPlayer && IntroPlayer->IsPlaying();
}

float ABlyskuchMenuController::GetIntroMovieTime() const
{
	return IntroPlayer ? float(IntroPlayer->GetTime().GetTotalSeconds()) : 0.f;
}

void ABlyskuchMenuController::SeekIntroMovie(float Seconds)
{
	if (IntroPlayer)
	{
		IntroPlayer->Seek(FTimespan::FromSeconds(Seconds));
	}
}

void ABlyskuchMenuController::PlayIntroScore(float StartSeconds)
{
	if (IntroScore)
	{
		IntroScore->Stop();
		IntroScore = nullptr;
	}
	if (IntroScoreSound)
	{
		IntroScore = UGameplayStatics::SpawnSound2D(this, IntroScoreSound, 1.f, 1.f, StartSeconds, nullptr, false, true);
		if (IntroScore)
		{
			IntroScore->bIsUISound = true;
		}
	}
}

void ABlyskuchMenuController::StopIntroScore(float FadeSeconds)
{
	if (IntroScore)
	{
		IntroScore->FadeOut(FMath::Max(FadeSeconds, 0.01f), 0.f);
	}
	if (IntroPlayer)
	{
		IntroPlayer->Close();
	}
}

void ABlyskuchMenuController::QuitToDesktop()
{
	UKismetSystemLibrary::QuitGame(this, this, EQuitPreference::Quit, false);
}

void ABlyskuchMenuController::OpenIsland()
{
	// the movie player keeps the loading screen running on its own thread while the map loads
	if (Assets.IsValid() && Assets->LoadingArt.IsValid() && IsMoviePlayerEnabled())
	{
		FLoadingScreenAttributes LS;
		LS.bAutoCompleteWhenLoadingCompletes = true;
		LS.bMoviesAreSkippable = false;
		LS.MinimumLoadingScreenDisplayTime = 1.5f;
		LS.WidgetLoadingScreen = SNew(SBlyskuchLoading).Art(Assets->LoadingArt).StartTime(0.75f);
		GetMoviePlayer()->SetupLoadingScreen(LS);
	}
	UGameplayStatics::OpenLevel(this, FName(TEXT("/Game/Maps/World")));
}

void ABlyskuchMenuController::ScheduleAutoShots()
{
	const FString Dir = FPaths::ProjectSavedDir() / TEXT("AutoShots");
	IFileManager::Get().MakeDirectory(*Dir, true);

	struct FShot { float Time; FString Name; TFunction<void()> Before; };
	TWeakObjectPtr<ABlyskuchMenuController> WeakThis(this);
	auto Menu = [WeakThis]() -> TSharedPtr<SBlyskuchMainMenu>
	{
		return WeakThis.IsValid() && WeakThis->FrontEnd.IsValid() ? WeakThis->FrontEnd->GetMenu() : nullptr;
	};

	const bool bSkip = FParse::Param(FCommandLine::Get(), TEXT("BlyskuchSkipIntro"));
	const float M = bSkip ? 0.f : 17.6f; // when the menu appears (the film starts ~0.5 s in)
	TArray<FShot> Shots;
	if (!bSkip)
	{
		Shots.Add({ 2.60f, TEXT("01_film"), nullptr });
		Shots.Add({ 5.62f, TEXT("02_strike"), nullptr });
		Shots.Add({ 7.00f, TEXT("03_xcollider"), nullptr });
		Shots.Add({ 10.0f, TEXT("03b_drone"), nullptr });
		Shots.Add({ 13.2f, TEXT("04_title"), nullptr });
	}
	Shots.Add({ M + 2.0f, TEXT("05_menu_lobby"), nullptr });
	Shots.Add({ M + 3.5f, TEXT("06_menu_story"), [Menu]() { if (auto Mn = Menu()) { Mn->SelectTab(1); } } });
	Shots.Add({ M + 5.0f, TEXT("07_menu_multiplayer"), [Menu]() { if (auto Mn = Menu()) { Mn->SelectTab(2); } } });
	Shots.Add({ M + 6.5f, TEXT("08_menu_soon"), [Menu]() { if (auto Mn = Menu()) { Mn->ActivateCurrent(); } } });
	Shots.Add({ M + 8.0f, TEXT("09_menu_quit"), [Menu]() { if (auto Mn = Menu()) { Mn->CloseModal(); Mn->OpenQuitPrompt(); } } });
	if (FParse::Param(FCommandLine::Get(), TEXT("BlyskuchLoadShot")))
	{
		// start the story: the loading screen, then the island (which takes its own shots and quits)
		Shots.Add({ M + 9.6f, TEXT("10_launch"), [Menu]() { if (auto Mn = Menu()) { Mn->CloseModal(); Mn->SelectTab(1); Mn->ActivateCurrent(); } } });
	}

	float Last = 0.f;
	for (const FShot& Shot : Shots)
	{
		if (Shot.Before)
		{
			FTimerHandle H;
			GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateLambda(Shot.Before), FMath::Max(0.01f, Shot.Time - 1.0f), false);
		}
		const FString File = Dir / (Shot.Name + TEXT(".png"));
		FTimerHandle H;
		GetWorldTimerManager().SetTimer(H, FTimerDelegate::CreateLambda([File]()
		{
			FScreenshotRequest::RequestScreenshot(File, true, false);
		}), Shot.Time, false);
		Last = Shot.Time;
	}
	FTimerHandle QuitHandle;
	GetWorldTimerManager().SetTimer(QuitHandle, FTimerDelegate::CreateWeakLambda(this, [this]() { QuitToDesktop(); }), Last + 1.5f, false);
}

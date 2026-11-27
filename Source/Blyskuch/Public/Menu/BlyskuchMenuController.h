#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "BlyskuchMenuController.generated.h"

class SBlyskuchFrontEnd;
class UAudioComponent;
class USoundBase;
class UTexture2D;
struct FBlyskuchUIAssets;

/** One-shot sounds used by the front end. Order must match SfxPaths in the .cpp. */
enum class EBlyskuchSfx : uint8
{
	UIHover,
	UITab,
	UISelect,
	UIBack,
	ThunderStrike,
	ThunderDistant1,
	ThunderDistant2,
	Crackle,
	LogoHit,
	Count
};

/**
 * Owns the front-end: loads the UI textures and sounds, puts the Slate front end
 * (intro -> main menu) into the viewport and plays audio on its behalf.
 *
 * Command line switches:
 *   -BlyskuchSkipIntro   go straight to the main menu
 *   -BlyskuchShots       capture verification screenshots to Saved/AutoShots and quit
 */
UCLASS()
class BLYSKUCH_API ABlyskuchMenuController : public APlayerController
{
	GENERATED_BODY()

public:
	ABlyskuchMenuController();

	void PlaySfx(EBlyskuchSfx Sfx, float Volume = 1.f, float Pitch = 1.f);
	void SetRainVolume(float Volume, float FadeSeconds);
	void SetMusicVolume(float Volume, float FadeSeconds);
	void SetMenuCursorVisible(bool bVisible);
	void QuitToDesktop();
	/** Story mode: load the island level. */
	void OpenIsland();

	// intro film and its soundtrack (S_IntroScore is locked to the film)
	bool IsIntroMoviePlaying() const;
	float GetIntroMovieTime() const;
	void SeekIntroMovie(float Seconds);
	void PlayIntroScore(float StartSeconds);
	void StopIntroScore(float FadeSeconds);

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	UTexture2D* LoadUITexture(const TCHAR* Name);
	UAudioComponent* MakeLoop(const TCHAR* SoundName);
	void FocusFrontEnd();
	void ScheduleAutoShots();

	UPROPERTY(Transient)
	TArray<TObjectPtr<UTexture2D>> LoadedTextures;

	UPROPERTY(Transient)
	TArray<TObjectPtr<USoundBase>> Sfx;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> RainLoop;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> MusicLoop;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> IntroScore;

	UPROPERTY(Transient)
	TObjectPtr<USoundBase> IntroScoreSound;

	UPROPERTY(Transient)
	TObjectPtr<class UMediaPlayer> IntroPlayer;

	UPROPERTY(Transient)
	TObjectPtr<class UMediaTexture> IntroTexture;

	UPROPERTY(Transient)
	TObjectPtr<class UFileMediaSource> IntroSource;

	TSharedPtr<FBlyskuchUIAssets> Assets;
	TSharedPtr<SBlyskuchFrontEnd> FrontEnd;
};

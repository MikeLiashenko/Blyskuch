#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "BlyskuchIslandGameMode.generated.h"

/** Story mode, stage 1: explore Bliskuch Island with a free-flying camera. */
UCLASS()
class BLYSKUCH_API ABlyskuchIslandGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	ABlyskuchIslandGameMode();
};

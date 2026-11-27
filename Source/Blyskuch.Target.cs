using UnrealBuildTool;

public class BlyskuchTarget : TargetRules
{
	public BlyskuchTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("Blyskuch");
	}
}

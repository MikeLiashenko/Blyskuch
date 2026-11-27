using UnrealBuildTool;

public class BlyskuchEditorTarget : TargetRules
{
	public BlyskuchEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("Blyskuch");
		ExtraModuleNames.Add("BlyskuchEditor");
	}
}

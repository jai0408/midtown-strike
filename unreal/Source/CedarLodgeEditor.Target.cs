using UnrealBuildTool;

public class CedarLodgeEditorTarget : TargetRules
{
	public CedarLodgeEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("CedarLodge");
	}
}

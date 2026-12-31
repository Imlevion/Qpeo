package id.qpeo.local;

/** Explicit destinations; unknown/custom providers never launch an app. */
public final class ProviderDestination {
    private ProviderDestination(){}
    public static String appPackage(String provider){
        switch(provider){
            case "claude":return "com.anthropic.claude";
            case "chatgpt":return "com.openai.chatgpt";
            case "gemini":return "com.google.android.apps.bard";
            default:return null;
        }
    }
    public static String webChat(String provider){
        switch(provider){
            case "claude":return "https://claude.ai/new";
            case "chatgpt":return "https://chatgpt.com/";
            case "gemini":return "https://gemini.google.com/app";
            default:return null;
        }
    }
    public static boolean isAiPackage(String pkg){
        return "com.anthropic.claude".equals(pkg)||"com.openai.chatgpt".equals(pkg)||"com.google.android.apps.bard".equals(pkg);
    }
}

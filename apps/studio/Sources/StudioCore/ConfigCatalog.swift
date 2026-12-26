import Foundation

/// User-facing names and explanations for settings. The engine schema only has generated titles.
public enum ConfigCatalog {
    public struct Text: Sendable {
        public let title: String
        public let help: String
        init(_ title: String, _ help: String) { self.title = title; self.help = help }
    }

    public static let groups: [String: (title: String, icon: String)] = [
        "content": ("Language", "globe"),
        "autonomy": ("Approvals", "hand.raised"),
        "self_improve": ("Self-improvement", "arrow.up.forward.circle"),
        "cadence": ("Schedule", "calendar.badge.clock"),
        "budget": ("Budget", "dollarsign.circle"),
        "models": ("AI models", "cpu"),
        "limits": ("Parallel work", "square.stack.3d.up"),
        "video": ("Video", "film"),
        "research": ("Research", "magnifyingglass"),
        "engagement": ("Engagement", "bubble.left.and.bubble.right"),
        "publishing": ("Publishing", "paperplane"),
        "notifications": ("Notifications", "bell"),
    ]

    /// In display order.
    static let ordered: KeyValuePairs<String, Text> = [
        "content.language": .init("Language", "Language of the script, voice and captions."),
        "content.words_per_second": .init("Speaking speed", "Words per second, used to fit the script to the video length."),
        "autonomy.publish_mode": .init("Publishing", "Review waits for your approval before each post. Auto posts without asking."),
        "autonomy.engage_mode": .init("Replies and likes", "Whether replies and likes go out without your approval."),
        "autonomy.review_timeout_hours": .init("Review time limit", "Hours to wait for your review."),
        "autonomy.review_timeout_action": .init("When time runs out", "What happens to a video nobody reviewed in time."),
        "self_improve.soft_changes": .init("Playbook and settings", "Small changes learned from results."),
        "self_improve.skill_changes": .init("Skills", "Changes to the agent's skills. Always need your approval."),
        "self_improve.code_changes": .init("Code", "Changes to the app's code. Always need your approval."),
        "self_improve.experiments_enabled": .init("Run experiments", "Try variants and keep what performs better."),
        "self_improve.rnd_schedule": .init("Look for new tools", "How often to search for new tools, models and techniques."),
        "cadence.videos": .init("Videos per period", "How many videos to make in each period."),
        "cadence.days": .init("Period length", "Days in one period."),
        "cadence.posting_windows": .init("Posting windows", "Time ranges for posting, separated by commas, such as 11:00-13:00."),
        "cadence.timezone": .init("Time zone", "Time zone of the posting windows, such as America/New_York."),
        "cadence.min_gap_minutes": .init("Minimum gap", "Minutes between two posts."),
        "cadence.max_per_day": .init("Most posts per day", "Never post more than this in one day."),
        "cadence.auto_produce": .init("Make videos automatically", "Start a new video whenever fewer than the buffer are waiting. Each one still waits for your review when Publishing is Review."),
        "cadence.lead_days": .init("Buffer (days)", "How many days of videos to keep made ahead."),
        "budget.monthly_cap_usd": .init("Monthly limit", "US dollars per calendar month."),
        "budget.per_video_cap_usd": .init("Limit per video", "US dollars for one video."),
        "budget.on_exceed": .init("When a limit is reached", "Pause the work, or continue with cheaper models."),
        "models.llm_auth": .init("Claude access", "Use the Claude CLI login on this Mac, or an Anthropic API key."),
        "models.concurrency": .init("Agents at once", "How many agents may work at the same time."),
        "models.by_step": .init("Model per step", "Steps not listed here use the default."),
        "limits.renders": .init("Renders at once", "Each render uses a lot of CPU."),
        "limits.browsers": .init("Browsers at once", "Browser sessions open at the same time."),
        "video.min_seconds": .init("Shortest video", "Seconds."),
        "video.max_seconds": .init("Longest video", "Seconds."),
        "video.formats": .init("Frame shapes", "One video is made in every shape you pick. The first one is reviewed."),
        "video.render_mode": .init("Scene style", "Kit uses ready-made scenes. Bespoke has an agent draw the opening, for about a dollar more. Auto draws it only while the budget allows."),
        "video.tts_provider": .init("Voice service", "Automatic uses the voice on this Mac for Vietnamese and Edge for English. If one fails, the other speaks."),
        "video.voice": .init("Edge voice", "Online voice for each language."),
        "video.local_voice": .init("Voice on this Mac", "Kokoro voice for English, VieNeu voice for Vietnamese. Install with scripts/install-voices.sh."),
        "video.tts_rate": .init("Voice speed", "Relative speed, such as +8%."),
        "video.music": .init("Background music", "Add music under the voice."),
        "video.visual_sources": .init("Pictures from", "Where scene pictures come from."),
        "video.characters": .init("Characters", "Whether videos use a recurring character."),
        "video.qc_min_score": .init("Lowest quality score", "Videos below this score go back for fixes."),
        "video.qc_max_loops": .init("Most fix rounds", "How many times a video may go back for fixes."),
        "research.sources": .init("Trend sources", "Separated by commas."),
        "research.country": .init("Trend country", "Country code for each language."),
        "research.refresh_hours": .init("Refresh every", "Hours between trend scans."),
        "engagement.reply_own_comments": .init("Reply to comments", "Answer comments on your own videos."),
        "engagement.replies_per_day": .init("Replies per day", "Most replies in one day."),
        "engagement.likes_per_day": .init("Likes per day", "Not available: automatic likes count as fake engagement on YouTube, and TikTok has no API for them."),
        "engagement.watch_minutes_per_day": .init("Watch time per day", "Not available: watching in the niche would need a hidden browser, which the app does not use."),
        "engagement.human_delay_range": .init("Pause between actions", "Shortest and longest pause in seconds, such as 4, 25."),
        "publishing.adapter": .init("Post through", "How videos reach the platform."),
        "publishing.ai_label": .init("Label as AI-generated", "Always on. Platforms require this label."),
        "publishing.tiktok_mode": .init("TikTok way", "Inbox: you finish each post in the TikTok app. Direct: posted with its caption and AI label; private until TikTok reviews the app."),
        "publishing.tiktok_privacy": .init("TikTok visibility", "For direct posts. TikTok keeps them private until it has reviewed the app."),
        "publishing.youtube_daily_units": .init("YouTube daily quota", "Units your Google Cloud project gets each day (10,000 unless Google raised it). Reading statistics stops at 80 % so uploads always fit."),
        "publishing.sign_in_browser": .init("Browser for signing in", "The app name of the browser where you are signed in, such as Brave Browser. Empty: the Mac's default browser."),
        "publishing.youtube_privacy": .init("YouTube visibility", "Who can see a video right after the upload. Private until you trust the results."),
        "publishing.attach_products": .init("Attach products", "Add shop products to videos."),
        "publishing.warmup_days": .init("Warm-up", "Days a new account waits before its first post."),
        "publishing.max_shoppable_per_day": .init("Product videos per day", "Most videos with products in one day."),
        "notifications.macos": .init("Mac notifications", "Show notifications on this Mac."),
        "notifications.telegram": .init("Telegram", "Needs a Telegram bot token under API keys."),
        "notifications.telegram_chat_id": .init("Telegram chat id", "Send your bot a message, then open api.telegram.org/bot<token>/getUpdates and copy chat.id."),
        "notifications.events": .init("Notify about", "Any of needs_human, run_failed, budget_blocked, login_expired, comment_drafted, separated by commas."),
    ]

    public static let fields = Dictionary(uniqueKeysWithValues: ordered.map { ($0.key, $0.value) })
    static let position = Dictionary(uniqueKeysWithValues: ordered.enumerated().map { ($1.key, $0) })

    static let choices: [String: String] = [
        "en": "English", "vi": "Tiếng Việt", "9x16": "9:16 TikTok, Shorts, Reels", "16x9": "16:9 YouTube", "1x1": "1:1 square", "4x5": "4:5 Instagram feed",
        "auto": "Automatic", "local": "This Mac", "edge": "Edge (online)", "claude_cli": "Claude CLI login", "api_key": "API key",
        "downgrade_models": "Use cheaper models", "propose": "Ask me first", "api": "Official API",
        "inbox": "Inbox, finish in the app", "direct": "Direct post", "SELF_ONLY": "Only me", "MUTUAL_FOLLOW_FRIENDS": "Friends",
        "FOLLOWER_OF_CREATOR": "Followers", "PUBLIC_TO_EVERYONE": "Everyone",
    ]
    public static func choice(_ raw: String) -> String { choices[raw] ?? Naming.humanize(raw) }
}

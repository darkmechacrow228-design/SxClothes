# English strings (default catalog). Keys must stay in parity with ru.py (tested).
MESSAGES = {
    "common": {
        "back": "◀️ Back",
        "cancel": "❌ Cancel",
        "done": "✅ Done",
        "yes": "Yes",
        "no": "No",
        "skip": "Skip ▸",
        "menu": "🏠 Main menu",
        "loading": "Thinking…",
        "empty": "Nothing here yet.",
        "page": "Page {page}/{total}",
        "try_again": "Try again",
    },
    "start": {
        "welcome": "👋 Hi, {name}! I'm SxClothes — your personal AI stylist.",
        "intro": (
            "I know what's in your wardrobe, check the weather, and answer the "
            "everyday question: “What should I wear?”\n\n"
            "Tell me where you're going, when, and I'll build outfits from the "
            "clothes YOU own."
        ),
        "choose_language": "Choose your language / Выберите язык:",
        "returning": "Welcome back, {name}! 👔",
    },
    "onboarding": {
        "quiz_intro": "A few quick questions so I understand your style (you can skip any of them).",
        "q_style": "Which overall style is closest to yours?",
        "q_style_casual": "Casual",
        "q_style_smart": "Smart casual",
        "q_style_street": "Streetwear",
        "q_style_classic": "Classic / formal",
        "q_colors": "Favorite colors?",
        "q_disliked_colors": "Colors you avoid?",
        "q_bright": "How do you feel about bright colors?",
        "q_bright_love": "Love them",
        "q_bright_ok": "Sometimes",
        "q_bright_neutral": "Prefer neutrals",
        "q_comfort": "Comfort or visual impact?",
        "q_comfort_comfort": "Comfort first",
        "q_comfort_balance": "Balance",
        "q_comfort_look": "Look first",
        "q_footwear": "Go-to footwear?",
        "q_footwear_sneakers": "Sneakers",
        "q_footwear_formal": "Formal shoes",
        "q_footwear_boots": "Boots",
        "q_footwear_mixed": "Depends",
        "q_experiments": "How experimental is your style?",
        "q_experiments_low": "I keep it consistent",
        "q_experiments_mid": "Open to new combos",
        "q_experiments_high": "Surprise me",
        "profile_intro": "Optional: a couple of details to improve visuals. You can skip.",
        "q_height": "Your approximate height (cm)?",
        "q_build": "Body build?",
        "q_build_slim": "Slim",
        "q_build_regular": "Regular",
        "q_build_athletic": "Athletic",
        "q_build_plus": "Plus",
        "q_presentation": "Presentation preference (for visuals only)?",
        "q_presentation_neutral": "Neutral",
        "q_presentation_male": "Masculine",
        "q_presentation_female": "Feminine",
        "photo_offer": "You can later add an optional photo in Settings. Never required.",
        "finished": "🎉 Done! Let's fill your wardrobe — press “Add item” below.",
        "free_pro_explain": (
            "🆓 Free: {items} wardrobe items and {recs} outfit picks per month.\n"
            "💎 PRO: unlimited everything, memory, history — {price} RUB/month, "
            "first {trial} days free."
        ),
    },
    "menu": {
        "wardrobe": "👔 My wardrobe",
        "outfit": "✨ Choose an outfit",
        "weather": "🌤 Weather",
        "favorites": "❤️ Favorite outfits",
        "settings": "⚙️ Settings",
        "premium": "💎 Premium",
        "hint": "Tip: you can also just write me something like\n“Tomorrow 19:00 dinner at a restaurant, what do I wear?”",
        "trial_badge": "💎 PRO trial: {days} days left",
        "pro_badge": "💎 PRO active",
    },
    "wardrobe": {
        "title": "👔 Your wardrobe",
        "count": "{count} items",
        "free_count": "{count}/{limit} items on Free plan",
        "empty": "Your wardrobe is empty. Add your first item!",
        "add_item": "➕ Add item",
        "add_text_prompt": "Describe the item in one message.\nExample: “white oxford shirt, smart casual”.",
        "add_photo_prompt": "Send one or more photos of the item. You can add a description with the photo.",
        "saved": "Saved: {name}",
        "item_added": "✅ Added “{name}” to your wardrobe.",
        "limit_reached": (
            "You've reached the Free limit of {limit} items. "
            "Your wardrobe stays safe — upgrade to PRO for unlimited items."
        ),
        "upgrade": "💎 Upgrade to PRO",
        "upload_limit": "Upload limit reached for this hour. Try again later.",
        "analyzing": "🔍 Analyzing…",
        "analysis_result": "Here's what I recognized. Correct anything if needed:",
        "confirm": "✅ Looks right",
        "category": "Category",
        "name": "Name",
        "color": "Color",
        "style": "Style",
        "formality": "Formality",
        "brand": "Brand",
        "material": "Material",
        "pattern": "Pattern",
        "season": "Season",
        "temperature": "Temperature range",
        "favorite": "❤️ Favorite",
        "unfavorite": "💔 Remove from favorites",
        "unavailable": "🚫 Don't use for now",
        "restore": "♻️ Use again",
        "delete": "🗑 Delete",
        "delete_confirm": "Delete “{name}” permanently?",
        "deleted": "Deleted.",
        "unavailable_set": "I'll skip this item in future suggestions.",
        "restored": "Item is back in rotation.",
        "edit": "✏️ Edit",
        "edit_prompt": "What should I change? For example: “this is an overshirt”, “color: blue”.",
        "edit_applied": "Updated ✅",
        "search_prompt": "Search: send a word (e.g. “jeans”, “black”).",
        "search_results": "Results for “{query}”:",
        "no_results": "Nothing found for “{query}”.",
        "browse_all": "🗂 All items",
        "favorites_title": "⭐ Favorite items",
        "photo_too_large": "The photo is too large (max {mb} MB).",
        "photo_invalid": "That file doesn't look like a valid image.",
        "cat_tops": "Tops",
        "cat_bottoms": "Bottoms",
        "cat_outerwear": "Outerwear",
        "cat_shoes": "Shoes",
        "cat_accessories": "Accessories",
        "cat_seasonal": "Seasonal accessories",
        "multi_photo": "Got it — {n} photo(s) attached to the item.",
    },
    "outfit": {
        "prompt": "Tell me about your plans — I'll pick the outfit.\nExample: “Tomorrow 19:00, dinner in the center, then a walk.”",
        "today": "👕 What should I wear today?",
        "tomorrow": "📅 Tomorrow",
        "custom": "✍️ Describe the occasion",
        "where": "Where will you be? (city or share location)",
        "when": "What time are you leaving?",
        "thinking": "🎨 Putting looks together…",
        "quota_reached": (
            "You've used your {limit} free outfit picks this month. "
            "💎 PRO gives unlimited picks, memory and history."
        ),
        "none_found": (
            "I couldn't build a complete outfit for these conditions.\n"
            "Closest option: {closest}\n"
            "Blocked by: {reason}\n"
            "Adding a “{missing}” to your wardrobe would fix this."
        ),
        "outfit_n": "Outfit {n} — {label}",
        "label_best": "Best overall",
        "label_relaxed": "More relaxed",
        "label_expressive": "More expressive",
        "why": "Why: {reason}",
        "weather_line": "Weather: {temp_min}…{temp_max}°C, {conditions}",
        "regenerate": "🔄 Other options",
        "feedback_like": "👍",
        "feedback_dislike": "👎",
        "feedback_save": "❤️ Save",
        "feedback_change": "✏️ Change",
        "feedback_thanks": "Thanks! I'll remember that. 💾",
        "feedback_saved": "Saved to favorites ❤️",
        "modify_prompt": "What would you change? Examples: “more casual”, “no jacket”, “warmer”, “use sneakers”.",
        "modified": "Here's the updated suggestion:",
        "warn_practical": "Heads-up: with {temp}°C and {conditions}, this is possible but I wouldn't recommend it. A safer alternative: {alternative}.",
        "visual": "🖼 Visual",
        "visual_unavailable": "(visualization unavailable — here are the items)",
    },
    "weather": {
        "title": "🌤 Weather",
        "now": "Now: {temp}°C (feels like {feels}), {conditions}",
        "today": "Today: {min}…{max}°C",
        "rain_chance": "Rain chance: {pct}%",
        "wind": "Wind: {speed} m/s",
        "hour_line": "{hour}:00 — {temp}°C, {conditions}",
        "set_location": "📍 Set location",
        "location_prompt": "Send a city name or share your location.",
        "location_set": "Location saved: {place}",
        "location_cleared": "Location cleared.",
        "unavailable": "I couldn't get fresh weather right now. I'll use the latest available forecast.",
        "impact": "Tip: layering matters — {tip}",
    },
    "premium": {
        "title": "💎 SxClothes PRO",
        "subtitle": "Your personal AI stylist",
        "benefits": (
            "✓ Unlimited wardrobe\n"
            "✓ Unlimited outfit generation\n"
            "✓ Personal style memory\n"
            "✓ Outfit history\n"
            "✓ Weather-aware recommendations\n"
            "✓ Context-aware styling\n"
            "✓ Personalized picks\n"
            "✓ Advanced outfit planning"
        ),
        "price": "{price} RUB/month",
        "trial_line": "First {days} days free, cancel anytime.",
        "start_trial": "🎉 Start free trial",
        "subscribe": "💎 Subscribe for {stars} Stars",
        "active": "💎 PRO is active until {date}.",
        "trial_active": "💎 PRO trial active until {date}.",
        "payment_ok": "🎉 PRO is active. Thank you!",
        "payment_failed": "Payment was not completed.",
        "manage": "Manage subscription in Settings.",
        "promo_have": "🎁 I have a promo code",
        "promo_prompt": "Send your promo code:",
        "promo_invalid": "This code is invalid, expired or fully used.",
        "promo_ok": "🎉 Promo applied: +{days} days of PRO.",
        "promo_used": "You've already used this code.",
        "renew_note": "Renews monthly. Manage or cancel anytime in Settings.",
    },
    "settings": {
        "title": "⚙️ Settings",
        "language": "🌐 Language",
        "location": "📍 Location",
        "profile": "🧍 Visual profile",
        "memory": "🧠 What SxClothes knows about my style",
        "notifications": "🔔 Notifications",
        "subscription": "💎 Subscription",
        "reset_style": "🔄 Reset my style memory",
        "delete_account": "🗑 Delete my account",
        "delete_confirm": (
            "⚠️ This will permanently delete your account, wardrobe, photos, "
            "history and personalization. This cannot be undone.\n\nDelete everything?"
        ),
        "delete_yes": "🗑 Yes, delete everything",
        "deleted": "Your data has been deleted. Goodbye! 👋",
        "reset_done": "Style memory reset. Your wardrobe is untouched.",
        "plan_line": "Plan: {plan}",
        "period_line": "Current period: until {date}",
        "autorenew_on": "Auto-renew: on",
        "autorenew_off": "Auto-renew: off (expires {date})",
        "cancel_sub": "Cancel auto-renew",
        "cancel_done": "Auto-renew cancelled. PRO stays active until {date}.",
        "memory_empty": "I haven't learned your style yet. Use me more!",
        "memory_intro": "What I've learned (you can edit or reset this):",
        "memory_reset_item": "Reset",
        "notif_on": "🔔 On",
        "notif_off": "🔕 Off",
        "notif_prompt": "Choose which notifications to keep. I only send what's useful.",
        "profile_line": "Height: {height} cm · Build: {build} · Presentation: {presentation}",
        "profile_photo": "Photo (optional, private)",
        "profile_photo_set": "Photo saved. It stays private and is never shared.",
        "profile_photo_deleted": "Photo deleted.",
        "profile_delete_photo": "Delete photo",
        "terms": "📜 Terms",
        "privacy": "🔒 Privacy",
    },
    "terms": {
        "body": (
            "SxClothes is an AI styling assistant. Style advice is a suggestion, "
            "not a guarantee. Weather guidance is practical, not meteorological "
            "advice. Full terms placeholder — configure real text before public launch."
        ),
        "privacy_body": (
            "Your wardrobe, photos and preferences are private. They are never "
            "shown to other users or used for public purposes. You can export "
            "or delete everything at any time in Settings."
        ),
    },
    "referral": {
        "title": "🤝 Invite friends",
        "explain": (
            "Invite a friend — you both get {days} days of PRO when they add "
            "their first wardrobe item."
        ),
        "your_code": "Your invite link:",
        "stats": "Invited: {invited} · Rewards: {rewarded}",
    },
    "support": {
        "pay_title": "💳 Payment support",
        "pay_intro": "Describe the problem: missing PRO, payment issue or unexpected state.",
        "pay_prompt": "Send your message:",
        "pay_sent": "Thanks! Support ticket #{ticket} created. We'll reply soon.",
        "human": "Write to @your_support (configure SUPPORT_USERNAME before launch).",
    },
    "errors": {
        "generic": "Something went wrong. Please try again.",
        "rate_limited": "You're going a bit fast — try again in a moment. 🐢",
        "maintenance": "I'm briefly unavailable. Please try again in a couple of minutes.",
        "ai_down": "My styling brain hiccuped — here's a solid pick anyway.",
    },
    "admin": {
        "denied": "This section is for administrators only.",
        "panel": "🛠 Admin",
        "stats": (
            "Users: {users} (new 7d: {new_users})\n"
            "Active (DAU/MAU): {dau}/{mau}\n"
            "Trials: {trials} · Paid: {paid}\n"
            "Conversion: {conversion}%\n"
            "Recommendations: {recommendations}\n"
            "AI cost (30d): ${ai_cost:.2f}\n"
            "Referrals rewarded: {referrals}"
        ),
        "user_lookup": "🔎 Find user",
        "user_prompt": "Send the Telegram user id:",
        "user_found": (
            "ID: {id}\nUsername: {username}\nLang: {lang}\n"
            "Registered: {registered}\nWardrobe: {items} items\n"
            "Plan: {plan}\nLast activity: {activity}\nAI cost: ${ai_cost:.2f}"
        ),
        "user_not_found": "User not found.",
        "grant": "🎁 Grant PRO days",
        "grant_prompt": "Send: <user_id> <days>",
        "grant_ok": "Granted {days} days to user {user_id}.",
        "block": "🚫 Block user",
        "unblock": "✅ Unblock user",
        "block_prompt": "Send the Telegram user id:",
        "block_ok": "User {user_id} blocked.",
        "unblock_ok": "User {user_id} unblocked.",
        "promo_create": "🎁 Create promo",
        "promo_prompt": "Send: <code> <days> <max_redemptions>",
        "promo_ok": "Promo {code} created ({days} days, max {max}).",
        "broadcast": "📣 Broadcast",
        "broadcast_prompt": "Send the message to broadcast:",
        "broadcast_confirm": "Broadcast to {users} users?",
        "broadcast_started": "Broadcast started.",
        "broadcast_done": "Broadcast finished: {sent} sent, {failed} failed.",
        "audit": "📋 Recent admin actions",
        "unknown_command": "Unknown admin action.",
    },
    "help": {
        "body": (
            "I'm SxClothes — I tell you what to wear.\n\n"
            "👔 /wardrobe — manage your clothes\n"
            "✨ /outfit — get a look for any occasion\n"
            "🌤 /weather — weather where you are\n"
            "💎 /premium — PRO plans\n"
            "🤝 /referral — invite friends\n"
            "⚙️ /settings — language, data, subscription\n"
            "💳 /paysupport — payment help\n\n"
            "Or just tell me your plans in plain words."
        ),
    },
    "cancel": {
        "cancelled": "Cancelled. Back to the menu.",
    },
    "consent": {
        "photo": "The photo is used only to improve your outfit visuals. Store it?",
    },
}

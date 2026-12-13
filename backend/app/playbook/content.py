"""The playbook text. Plain words on purpose. Edit freely.

Numbers here (lengths, hashtag counts) are good starting points that many creators
use, not rules from the platforms. Test them against your own stats page.
"""

HOOK_STYLES = [
    {
        "key": "result_first",
        "name": "Result first",
        "why": "People stay when they see the end result in the first second. Show it, then explain how.",
        "templates": [
            "This is what {topic} looks like after 30 days.",
            "We sold out in 2 days. Here is the {topic} that did it.",
            "From zero to this with {topic}. Here is how.",
        ],
        "example": "We made ₦480,000 from one post. Here is exactly what we posted.",
    },
    {
        "key": "mistake",
        "name": "The mistake",
        "why": "Nobody wants to be the one doing it wrong. A mistake hook makes people check themselves.",
        "templates": [
            "Stop making this mistake with {topic}.",
            "3 mistakes people make when buying {topic}.",
            "You are using {topic} wrong. Here is why.",
        ],
        "example": "Stop posting your price in the comments. Do this instead.",
    },
    {
        "key": "question",
        "name": "Direct question",
        "why": "A question the viewer answers in their head pulls them in. Make it about their problem.",
        "templates": [
            "Why is nobody talking about {topic}?",
            "Do you know what makes good {topic} different?",
            "Still struggling with {topic}?",
        ],
        "example": "Why do your customers read your message and not reply?",
    },
    {
        "key": "number_list",
        "name": "Number list",
        "why": "A number tells people how long it will take and promises a clear payoff.",
        "templates": [
            "3 things to check before you buy {topic}.",
            "5 ways to use {topic} you did not know.",
            "2 reasons {topic} is worth it.",
        ],
        "example": "3 things to check before you pay any vendor online.",
    },
    {
        "key": "call_out",
        "name": "Call out the viewer",
        "why": "Naming exactly who it is for makes that person stop. Everyone else scrolls, which is fine.",
        "templates": [
            "If you sell {topic}, watch this.",
            "This is for anyone tired of bad {topic}.",
            "Small business owners, this {topic} tip is for you.",
        ],
        "example": "If you sell on WhatsApp, you need to hear this.",
    },
    {
        "key": "curiosity",
        "name": "Curiosity gap",
        "why": "Open a question and answer it at the end. The brain wants to close the loop.",
        "templates": [
            "Nobody tells you this about {topic}.",
            "The truth about {topic} that sellers hide.",
            "Watch what happens when we try {topic}.",
        ],
        "example": "Nobody tells you this before you start a food business.",
    },
    {
        "key": "story",
        "name": "Short story",
        "why": "Stories hold attention when they start in the middle of the action, not with background.",
        "templates": [
            "A customer sent this message about {topic} and I had to share it.",
            "Last week a customer almost gave up on {topic}. Then this happened.",
            "I nearly quit {topic}. Here is what changed.",
        ],
        "example": "A customer called me at 11pm because of this one product.",
    },
    {
        "key": "before_after",
        "name": "Before and after",
        "why": "Change is easy to see and easy to believe. Put the two side by side fast.",
        "templates": [
            "Before and after {topic}. Swipe to see.",
            "Same budget, two results. The difference is {topic}.",
            "What changed? Just {topic}.",
        ],
        "example": "Same room, ₦50,000, one weekend. Before and after.",
    },
    {
        "key": "contrarian",
        "name": "Bold opinion",
        "why": "Saying something people do not expect stops the scroll. Only say what you can back up.",
        "templates": [
            "Unpopular opinion: you do not need expensive {topic}.",
            "Cheap {topic} is costing you more than you think.",
            "Everyone is wrong about {topic}.",
        ],
        "example": "Unpopular opinion: posting every day is hurting your page.",
    },
    {
        "key": "how_to",
        "name": "Quick how-to",
        "why": "Promise a skill in a short time and deliver it. These get saved and shared.",
        "templates": [
            "How to pick the right {topic} in 30 seconds.",
            "The easiest way to get started with {topic}.",
            "Here is how we make {topic} step by step.",
        ],
        "example": "How to take product photos with your phone in 60 seconds.",
    },
]

VIDEO_RULES = [
    {"title": "Win the first 3 seconds",
     "body": "Most people decide in the first 1 to 3 seconds. Say the hook, show it as on-screen text, and show "
             "something moving at the same time. No logo intro, no 'hello guys'."},
    {"title": "Show the payoff early",
     "body": "Show a glimpse of the result at the start, then show how you got there. People stay to see the full thing."},
    {"title": "Add captions",
     "body": "Many people watch with sound off. Burn in captions or use the app's caption tool. Big text, high contrast."},
    {"title": "Keep the safe zone clear",
     "body": "Vertical 9:16 (1080 x 1920). Keep text away from the top, the bottom and the right edge where the "
             "buttons and caption sit."},
    {"title": "Cut every pause",
     "body": "Remove breaths, 'umm', and slow parts. Change the shot, angle or zoom every 2 to 4 seconds."},
    {"title": "One video, one idea",
     "body": "Do not cram five tips. One clear idea per video is easier to watch to the end and easier to share."},
    {"title": "End with one action",
     "body": "Ask for one thing: comment a word, follow, save, or send a message. Comment prompts like "
             "'comment PRICE' also feed your auto replies."},
    {"title": "Make it loop",
     "body": "If the last line leads back into the first, people watch twice. Watch time goes up."},
    {"title": "Use real people and real products",
     "body": "Faces, hands and real customers beat stock clips. Phone video in good light is enough."},
    {"title": "Post the native file",
     "body": "Upload the video file to each platform instead of sharing a link to another app. Avoid other apps' watermarks."},
]

TEXT_RULES = [
    {"title": "The first line is the hook",
     "body": "Only the first line or two shows before 'more'. Make it a line that makes people tap."},
    {"title": "Short lines, white space",
     "body": "One idea per line. Break long text into short paragraphs so it reads easily on a phone."},
    {"title": "Write like you talk",
     "body": "Simple words. Talk to one person. Use 'you'. Your own language mix (English, Hausa, Pidgin) is fine "
             "if that is how your customers talk."},
    {"title": "Be specific",
     "body": "Numbers, prices, times and names make posts believable. 'Delivered in 24 hours in Kano' beats 'fast delivery'."},
    {"title": "Give before you ask",
     "body": "Most posts should teach, entertain or show. Sell in some of them, not all. A simple mix: 4 helpful posts, "
             "1 selling post."},
    {"title": "One call to action",
     "body": "End with one clear next step. Many asks means no action."},
    {"title": "Hashtags: few and relevant",
     "body": "Use a few tags that describe the post and your audience. Mix one broad, a few niche and one local or brand tag."},
    {"title": "Reply fast",
     "body": "Replies in the first hour keep the post alive and turn comments into sales. Your auto replies help here."},
    {"title": "Post when your people are online",
     "body": "Check the best times on your stats page and post then. Being regular matters more than posting a lot."},
]

PLATFORM_TIPS = {
    "general": {"name": "Any platform", "preview_chars": None, "tips": [
        "Hook in the first line or first 3 seconds.",
        "One idea per post.",
        "End with one clear action.",
    ]},
    "instagram": {"name": "Instagram", "preview_chars": 125, "max_chars": 2200, "hashtags": "3 to 5", "tips": [
        "Reels: vertical 9:16, hook in 3 seconds, captions on.",
        "Carousels get saved: put the hook on slide 1 and a reason to swipe.",
        "About 125 characters show before 'more', so front-load the caption.",
        "Use 3 to 5 relevant hashtags.",
        "Ask people to send the post to a friend; shares and saves help reach.",
    ]},
    "facebook": {"name": "Facebook", "preview_chars": 80, "max_chars": 63206, "hashtags": "0 to 2", "tips": [
        "Short posts with a photo or video do best on a phone.",
        "Reels reach people who do not follow you yet.",
        "Ask a simple question to get comments.",
        "Many pages put links in the first comment instead of the post.",
    ]},
    "tiktok": {"name": "TikTok", "preview_chars": 100, "max_chars": 2200, "hashtags": "3 to 5", "tips": [
        "Start talking or moving in the first second.",
        "Say keywords out loud and in the caption; TikTok search reads both.",
        "Trends help, but your twist on it matters more.",
        "Reply to comments with a video.",
        "15 to 60 seconds is a good start.",
    ]},
    "youtube": {"name": "YouTube", "preview_chars": 100, "max_chars": 5000, "hashtags": "2 to 3", "tips": [
        "Shorts: under 60 seconds, vertical, hook on frame one.",
        "Title and thumbnail are the hook for long videos.",
        "Put the main keyword early in the title.",
        "Say in the first 10 seconds what the viewer will get.",
    ]},
    "x": {"name": "X", "preview_chars": 280, "max_chars": 280, "hashtags": "0 to 2", "tips": [
        "One sharp line beats a long post.",
        "Threads: make the first post work on its own.",
        "Images and short videos stand out in the feed.",
        "Reply to people in your niche to get found.",
    ]},
    "linkedin": {"name": "LinkedIn", "preview_chars": 210, "max_chars": 3000, "hashtags": "about 3", "tips": [
        "About 210 characters show before 'see more'. Hook first.",
        "Short paragraphs, personal lessons and real numbers work well.",
        "Document posts (PDF carousels) get saved.",
        "Reply to every comment in the first hour.",
    ]},
    "threads": {"name": "Threads", "preview_chars": 500, "max_chars": 500, "hashtags": "1 topic tag", "tips": [
        "Conversational posts and questions do well.",
        "Post often, keep it casual.",
        "One topic tag helps people find the post.",
    ]},
    "telegram": {"name": "Telegram", "preview_chars": None, "max_chars": 4096, "tips": [
        "Channels are great for offers and restock news.",
        "Pin your price list and how to order.",
        "Bold the key line; keep messages short.",
    ]},
    "bluesky": {"name": "Bluesky", "preview_chars": 300, "max_chars": 300, "tips": [
        "Short, honest posts. Join feeds for your topic.",
        "Alt text on images is expected.",
    ]},
    "mastodon": {"name": "Mastodon", "preview_chars": 500, "max_chars": 500, "hashtags": "CamelCase tags", "tips": [
        "Hashtags are how people find you. Write them in CamelCase.",
        "Add alt text to images.",
    ]},
    "whatsapp": {"name": "WhatsApp", "preview_chars": None, "tips": [
        "Reply fast; customers on WhatsApp expect it.",
        "Use saved replies for prices, delivery and payment details.",
        "Status updates are a free daily shop window.",
    ]},
}

POST_FORMULAS = [
    "Show {topic} being made or packed, start to finish, in 20 seconds.",
    "3 questions customers always ask about {topic}, answered.",
    "A customer review of {topic}, with their permission, as a screenshot or short video.",
    "Before and after using {topic}.",
    "The mistake people make when choosing {topic}.",
    "A day in the life of running a {topic} business.",
    "Price breakdown: what you get for your money with {topic}.",
    "Unboxing {topic} from the customer's point of view.",
    "Myth vs fact about {topic}.",
    "Behind the scenes: where {topic} comes from.",
    "How to use {topic} in 3 steps.",
    "A limited offer on {topic}, with a clear end date.",
    "Answer one comment about {topic} with a full video.",
    "Compare two options of {topic} side by side.",
    "Your story: why you started selling {topic}.",
]

REPLY_STARTERS = [
    {"title": "Price", "shortcut": "/price",
     "body": "Hello {{first_name}}, thank you for asking. We have sent you a message with the price and options."},
    {"title": "Send a DM", "shortcut": "/dm",
     "body": "Hi {{first_name}}, please check your messages. We just sent you the details."},
    {"title": "Delivery", "shortcut": "/delivery",
     "body": "Yes {{first_name}}, we deliver. Send us your location and we will tell you the cost and time."},
    {"title": "Available", "shortcut": "/available",
     "body": "Yes, it is available {{first_name}}. Would you like to order now?"},
    {"title": "Thank you", "shortcut": "/thanks",
     "body": "Thank you so much {{first_name}}! We are happy you like it."},
    {"title": "Complaint", "shortcut": "/sorry",
     "body": "We are sorry about this {{first_name}}. Please send us your order number in a message and we will fix it today."},
    {"title": "Hausa: farashi", "shortcut": "/farashi",
     "body": "Sannu {{first_name}}, mun gode da tambaya. Mun turo maka farashi a sako."},
    {"title": "After hours", "shortcut": "/closed",
     "body": "Thanks for your message {{first_name}}. We are closed now and will reply first thing tomorrow morning."},
]

WEAK_OPENERS = (
    "hi ", "hi,", "hello", "hey guys", "good morning", "good evening", "good afternoon", "welcome back",
    "in this video", "today i want", "today we", "so today", "so,", "um", "i just wanted", "just wanted",
    "this is a post", "check out", "as you all know", "dear customers", "attention",
)

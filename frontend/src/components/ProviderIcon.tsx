import clsx from "clsx";

const STYLE: Record<string, [string, string]> = {
  facebook: ["#1877F2", "f"], instagram: ["#E1306C", "IG"], threads: ["#111", "@"], x: ["#111", "X"],
  linkedin: ["#0A66C2", "in"], tiktok: ["#111", "TT"], youtube: ["#FF0000", "YT"], telegram: ["#229ED9", "TG"],
  bluesky: ["#1185FE", "bs"], mastodon: ["#6364FF", "M"], whatsapp: ["#25D366", "WA"], demo: ["#0f5132", "D"],
};

export function ProviderIcon({ provider, size = "md" }: { provider: string; size?: "sm" | "md" | "lg" }) {
  const [bg, label] = STYLE[provider] || ["#78716c", provider.slice(0, 2).toUpperCase()];
  return (
    <span
      title={provider}
      className={clsx("inline-flex shrink-0 items-center justify-center rounded-md font-bold text-white",
        size === "sm" ? "h-5 w-5 text-[9px]" : size === "lg" ? "h-10 w-10 text-sm" : "h-7 w-7 text-[11px]")}
      style={{ background: bg }}
    >
      {label}
    </span>
  );
}

export const PROVIDER_NAMES: Record<string, string> = {
  facebook: "Facebook", instagram: "Instagram", threads: "Threads", x: "X", linkedin: "LinkedIn", tiktok: "TikTok",
  youtube: "YouTube", telegram: "Telegram", bluesky: "Bluesky", mastodon: "Mastodon", whatsapp: "WhatsApp", demo: "Demo",
};

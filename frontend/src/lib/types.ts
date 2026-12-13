export type Role = "owner" | "admin" | "editor" | "viewer";
export interface WorkspaceBrief { id: number; name: string; slug: string; role: Role }
export interface User { id: number; email: string; name: string; is_superadmin: boolean }
export interface Session { access_token: string; user: User; workspaces: WorkspaceBrief[] }

export interface Provider {
  key: string; name: string; auth: "token" | "oauth"; configured: boolean; required_settings: string[];
  credential_fields: { name: string; label: string; type: string; help?: string }[];
  max_chars: number | null; max_media: number; supports_images: boolean; supports_video: boolean;
  requires_media: boolean; can_publish: boolean; can_read_comments: boolean; can_read_messages: boolean;
  can_reply: boolean; can_metrics: boolean; docs_url: string; notes: string;
}
export interface Account {
  id: number; provider: string; external_id: string; name: string; handle: string; avatar_url: string;
  is_active: boolean; last_synced_at: string | null; last_error: string; token_expires_at: string | null;
}
export interface Media { id: number; filename: string; content_type: string; size: number; url: string; alt_text: string; kind: string }
export interface Target {
  id: number; account_id: number; custom_content: string | null; status: string; external_id: string; url: string;
  error: string; attempts: number; published_at: string | null; metrics: Record<string, number>;
}
export interface Post {
  id: number; content: string; status: string; scheduled_at: string | null; published_at: string | null;
  first_comment: string; tags: string[]; media_ids: number[]; campaign: string; track_links: boolean;
  created_at: string; targets: Target[]; media: Media[];
}
export interface Reply { id: number; text: string; source: string; status: string; error: string; sent_at: string | null; created_at: string; rule_id: number | null }
export interface InboxItem {
  id: number; account_id: number; kind: string; thread_key: string; target_id: number | null; contact_id: number | null;
  author_name: string; author_handle: string; text: string; received_at: string; status: string; is_outgoing: boolean;
  sentiment: string; intent: string; assigned_to: number | null; provider: string; account_name: string; pending_replies: Reply[];
}
export interface SavedReply { id: number; title: string; body: string; shortcut: string; tags: string[]; use_count: number }
export interface Rule {
  id: number; name: string; enabled: boolean; priority: number; account_ids: number[]; kinds: string[];
  match_type: string; keywords: string[]; pattern: string; when: string; action: string; saved_reply_id: number | null;
  text: string; ai_mode: string; cooldown_minutes: number; also_dm: boolean; dm_text: string; hits: number;
}
export interface Product { id: number; name: string; sku: string; description: string; price: number; currency: string; stock: number | null; image_url: string; active: boolean }
export interface Contact { id: number; name: string; handle: string; provider: string; phone: string; email: string; notes: string; tags: string[]; stage: string; last_seen_at: string | null }
export interface OrderItem { id?: number; product_id: number | null; name: string; quantity: number; unit_price: number | null }
export interface Order {
  id: number; number: string; customer_name: string; customer_phone: string; status: string; currency: string;
  subtotal: number; discount: number; shipping: number; total: number; source_provider: string; source_post_id: number | null;
  payment_ref: string; notes: string; created_at: string; items: OrderItem[]; contact_id: number | null;
}
export interface Link { id: number; slug: string; destination: string; title: string; utm_source: string; utm_medium: string; utm_campaign: string; clicks: number; short_url: string; created_at: string }

export type Artist = {
  id: string; name: string; slug: string; style_prompt: string; generation_rules: string;
  bpm_min: number | null; bpm_max: number | null; instrumental: boolean;
  default_track_count: number; storage_folder: string; created_at: string; updated_at: string;
};

export type Job = {
  id: string; artist_id: string; artist_name: string; status: string; requested_tracks: number;
  completed_tracks: number; error_message: string | null; screenshot_path: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
};

export type Track = {
  id: string; artist_id: string; artist_name: string; job_id: string | null; title: string;
  file_name: string; file_size: number; created_at: string;
};

export type BrowserState = { status: string; message: string; screenshot_path: string | null; updated_at: string };

export type ArtistPayload = Omit<Artist, "id" | "created_at" | "updated_at">;

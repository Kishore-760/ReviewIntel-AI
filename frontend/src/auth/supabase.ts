import { createClient } from "@supabase/supabase-js";

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL?.trim();
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim();

export const supabase =
  supabaseUrl && supabaseAnonKey
    ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: true,
      },
    })
    : null;

export const authRequired =
  import.meta.env.VITE_REQUIRE_AUTH?.trim().toLowerCase() === "true";

export const authConfigurationError =
  (authRequired || Boolean(supabaseUrl || supabaseAnonKey)) && !supabase
    ? "Set both VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY to enable secure sign-in."
    : null;

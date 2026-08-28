"""All Suno UI selectors live here so UI changes stay isolated."""

SELECTORS = {
    "challenge": "text=/captcha|verify you are human|cloudflare|security check/i",
    "login": "text=/sign in|log in|continue with google/i",
    "advanced_tab": "button:has-text('Advanced'), [role='tab']:has-text('Advanced')",
    "style_input": "textarea:visible",
    "instrumental_button": "button:has-text('Instrumental'), [role='switch'][aria-label*='Instrumental' i]",
    "create_button": "button:has-text('Create')",
    "track_card": ".clip-row",
    "generating": "text=/generating|creating|queued/i",
    "more_button": "button[aria-label='More options']",
    "download_menu": "text=Download",
    "wav_option": "text=WAV Audio",
    "track_title": "a[href*='/song/']",
}

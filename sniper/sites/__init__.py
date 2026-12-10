"""Site name (as used in watches.toml `site = ...`) -> check(watch, http) -> list[Slot]."""
from sniper.sites import apis, imperial, nintendo, release, sumo

CHECKERS = {
    "imperial": imperial.check,
    "nintendo-museum": nintendo.check,
    "nissan-heritage": apis.nissan,
    "shibuya-sky": apis.shibuya_sky,
    "teamlab-borderless": apis.teamlab_borderless,
    "kirby-cafe": apis.kirby_cafe,
    "page-change": apis.page_change,
    "sumo": sumo.check,
    "release-reminder": release.check,
}

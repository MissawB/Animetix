# Audio Assets Localization Guide

> 🛑 **SUPERSEDED — do not follow the procedure below (verified 2026-09-07).**
>
> This guide told you to create `frontend/public/sfx/` and download six MP3s into it. **That directory does not exist and nothing reads it** — following these steps now produces dead files.
>
> The mixkit `403` problem was real, but it was solved a different way: **the UI sounds are synthesized in the browser**. [`frontend/src/utils/SoundManager.ts`](../frontend/src/utils/SoundManager.ts) renders all six blips (`click`, `win`, `loss`, `unlock`, `reveal`, `error`) from a Web Audio oscillator.
>
> The reasoning is worth keeping, because it generalises: six short UI blips do not justify shipping, hotlinking, or licensing audio files. Synthesizing them means **no network request, no `media-src` to open in the CSP, and no third party to depend on** — which is a stronger fix than re-hosting, since re-hosting only moves the dependency.
>
> **To change a sound**, edit the `VOICES` table in `SoundManager.ts` (frequency, timing, duration, oscillator type, gain). Do not reintroduce audio files.
>
> One testing note that follows from the design: jsdom has no `AudioContext`, so `SoundManager.test.ts` stubs it. A sound that "works" in tests proves the call was made, not that anything was audible.

---

## Historical record: the original problem and procedure

*Kept for context only. The steps are obsolete.*

The application loaded sound effects by hotlinking MP3s from `assets.mixkit.co`. Mixkit added hotlinking protection, so every request returned `403 (Forbidden)`: in production the console filled with errors and the app was silent.

The procedure at the time was to host the files locally instead:

1. Create `frontend/public/sfx/`.
2. Download six preview MP3s from `assets.mixkit.co` (click, win, loss, unlock, reveal, error) and save them into that directory.
3. Repoint `SoundManager` at the local `/sfx/…` paths.

This was superseded before it shipped, in favour of synthesis.

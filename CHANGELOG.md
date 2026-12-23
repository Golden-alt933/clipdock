# Changelog

## 0.13.0 — 2026-12-23

- Fixed MP4s with missing frames that showed as black or "media offline" in DaVinci Resolve and other editors. yt-dlp quietly dropped a video fragment that still failed after 2 retries and joined the rest; downloads now retry 10 times with backoff and fail instead of skipping a fragment.
- A leftover `.part` file from a cancelled attempt is no longer resumed; every download starts clean.
- After an MP4 download, ClipDock checks every frame: it decodes the whole file and looks for timestamp gaps. If anything is missing or corrupt, it downloads the video once more.
- Variable frame rate video (common on Instagram and phone recordings), and any frames still missing, are rebuilt at a constant frame rate (nearest of 23.976/24/25/29.97/30/50/59.94/60) so every frame has exactly one picture in editors. Clean constant-rate H.264/AAC files are still left untouched.

## 0.12.1 — 2026-11-18

- `clipdock download` without a link now asks you to paste one. Pasted links skip the shell, so unquoted YouTube links with `&` (rejected by PowerShell, split by cmd and bash) no longer fail.
- README explains why links need quotes.

## 0.12.0 — 2026-11-17

- MP4 downloads now open in After Effects, Premiere Pro, DaVinci Resolve, and Final Cut. Instagram and YouTube often serve VP9/AV1 video inside `.mp4`, which those editors imported as audio only.
- Format selection prefers H.264 video and AAC audio at the chosen resolution.
- When only VP9, AV1, HEVC, 10-bit, or Opus streams exist, the finished MP4 is converted to H.264 (yuv420p) / AAC with FFmpeg; compatible streams are copied untouched.
- New `clipdock download --keep-codec` keeps the source codecs. The hosted site skips conversion.

## 0.11.0 — 2026-11-05

- Optional signed-in YouTube cookies for hosted sites: a Render secret file `youtube-cookies.txt` (or `CLIPDOCK_YOUTUBE_COOKIES`) is used for YouTube only, on a private writable copy. Falls back to WARP/direct when absent.
- `/api/route/probe` compares direct, WARP and cookie routes on the host.

## 0.10.1 — 2026-11-05

- `/api/route` also reports whether a fixed public YouTube video can be read from the server.

## 0.10.0 — 2026-11-05

- Hosted YouTube requests go through a free, user-space Cloudflare WARP proxy; Instagram and Pinterest stay direct. Falls back to direct if the proxy is down.
- Added `/api/route` to show whether YouTube is using WARP.

## 0.9.1 — 2026-11-05

- Include yt-dlp's browser-compatible networking dependency, enabling Instagram's public API extraction path and browser TLS fingerprints.
- Added a runtime dependency check so installations missing Instagram's browser transport fail verification.
- Verified the supplied Instagram Reel end to end on the public Render site; documented YouTube's remaining cloud-request rejection and alternative-host constraints.

## 0.9.0 — 2026-11-02

- Replaced the supported-platform text pills with matching YouTube, Instagram, and Pinterest logo badges in brand colors.
- Added beveled edges, depth, hover tilt, and a staggered light sweep; shine respects motion pause, hidden tabs, and reduced-motion settings.
- Kept accessible platform names and bundled the vector marks locally with their source and license.

## 0.8.5 — 2026-11-01

- Both pupils now receive one shared transform per frame, with matching horizontal and vertical travel and smoothing.
- Removed the smaller eye's separate movement limits that made it appear out of sync; preserved the main eye's response and fixed eyelids.

## 0.8.4 — 2026-11-01

- Increased pupil travel and cursor sensitivity so horizontal and vertical tracking remain visible at normal viewing size.
- Preserved the fixed eyelids, stable iris height, shared focus, and smooth response from the previous fixes.

## 0.8.3 — 2026-11-01

- Reduced vertical pupil travel and removed vertical iris scaling to soften the up/down rolling effect.
- Horizontal gaze stays steady when the cursor moves vertically, including near screen corners.

## 0.8.2 — 2026-11-01

- Both eyes now share one distant focus instead of independently converging toward the cursor near the face.
- Gradual viewport-based gaze mapping replaces the previous early travel limit, with smaller horizontal movement and restrained vertical movement.
- Added slight iris foreshortening and a quicker, non-overshooting response while keeping eye whites and eyelids stationary.

## 0.8.1 — 2026-11-01

- Fixed eye tracking moving the whole eye-region texture: only the iris and pupil cutouts now follow the cursor.
- Eye whites, eyelids, and eye corners use stationary backing layers, preserving the eye shape during tracking.

## 0.8.0 — 2026-11-01

- Slight independent swaying of the existing cloud areas while the statue stays still.
- Marble eyes track the cursor across the whole page using photo-textured, feathered eye layers.
- Eye and cloud layers stay aligned with the background when resizing or changing device orientation.
- Eye tracking shares the existing cursor animation loop and respects pause, reduced-motion, hidden tabs, and touch input.

## 0.7.0 — 2026-11-01

- Dark graphite camera with layered lens optics, mechanical keycaps with RGB lighting, and a dark editing timeline with colored tracks.
- Wider floating paths and smooth cursor-driven tilt, nearby-cursor repulsion, and lighting response.
- Cursor effects stop when settled and respect the motion toggle, reduced-motion settings, hidden tabs, and touch input.
- Updated README preview for the darker RGB background objects.

## 0.6.0 — 2026-11-01

- Full-screen Apollo sky background with slow camera movement and floating camera, keyboard, and timeline illustrations.
- Light frosted-glass panels and pill controls, with the background visible throughout the workspace.
- Self-hosted Manrope variable font with its bundled Open Font License.
- Background-motion pause/resume control, saved preference, reduced-motion support, and animation pausing in hidden tabs.
- Updated README preview and packaged assets for browser and CLI installs.

## 0.5.0 — 2026-11-01

- Sky-blue and cloud-white accents over deep navy, with bundled Apollo-inspired artwork.
- Decorative editing monitor, video tracks, audio waveform, and animated playhead.
- Glass-style pill URL field, rounded controls, and refined focus and hover feedback.
- Scroll-triggered section reveals and preview transitions, with reduced-motion and unsupported-browser fallbacks.
- Compressed local artwork ships with both the website and installed CLI package; no external image service is needed at runtime.

## 0.4.0 — 2026-11-01

- Dark creator workspace with warm orange accents, editorial typography, and responsive desktop/mobile layouts.
- Search saved media by title, platform, or output format, alongside the existing download filters.
- Paste-link button with a keyboard fallback when clipboard access is unavailable.
- Clear source-reading and connection states, keyboard focus styles, and reduced-motion support.
- Updated the README screenshot to match the new interface.
- Removed the three-step onboarding section and its sidebar shortcut for a more compact workspace.

## 0.3.0 — 2026-11-01

- Complete hosted website mode with bundled Python, Node.js, FFmpeg, and browser interface.
- Render free-plan Blueprint and Docker deployment, with a health endpoint.
- Separate signed browser sessions, private job lists/files/cancellation, and disabled local-machine controls online.
- Hosted file expiry, media size/duration limits, job timeout, request limits, and a supplementary transfer allowance.
- Website copy and Save file controls for visitors who have no local installation.
- Hosted privacy/limit tests and Docker build/smoke checks in CI.

## 0.2.0 — 2026-11-01

- MP3 bitrate selection: 128, 192, 256, or 320 kbps; new downloads default to 320 kbps.
- Best source audio output preserves the available native audio codec instead of converting to MP3.
- Added `--audio-bitrate` and `--format audio` to the CLI, with matching browser controls and history labels.
- MP3 filenames include bitrate to avoid reusing an older lower-bitrate CLI download.
- Fixed Instagram portrait Reels failing with "Requested format is not available": quality selection now uses the shorter video dimension and falls back when a preferred resolution is unavailable.
- Added regression tests for portrait selection, bitrate handling, source audio, and audio file delivery.
- Added explicit PowerShell/macOS CLI setup examples and macOS CI coverage.

## 0.1.0 — 2026-11-01

- Initial public release with a local browser interface.
- Public YouTube, Instagram, and Pinterest video extraction through yt-dlp.
- MP4/MP3, quality selection, two concurrent downloads, history, and cancellation.
- Cross-platform `clipdock serve`, `download`, and `doctor` commands.
- Installable Python package with bundled browser assets.
- Windows launch/stop/update shortcuts and Linux/macOS setup instructions.
- Offline tests and a Windows/Linux GitHub Actions matrix.

# Video links in SignConnect
Choose **Video link**, paste one link, press **Analyse video**. The app identifies the source,
retrieves the file if permitted, and runs the same frames → landmarks → model pipeline as uploads,
with the same thresholds. If it cannot, it says "Not analysed" and offers another link or upload.

## Real-link results (running app, headless browser, December 2026)
| Source | Link tested | Retrieved | Analysed |
|---|---|---|---|
| Direct file | Wikimedia Commons "Hello" in Nigerian Sign Language (.webm) | Yes, 0.3 MB | Yes: 26/32 frames with hands, Unknown (39%) |
| Missing direct file | upload.wikimedia.org/.../Sahay_no_such_file.webm | No (HTTP 404) | No |
| YouTube | youtube.com/watch?v=jNQXAC9IVRw | Not attempted | No |
| Instagram | instagram.com/p/fA9uwTtkSN/ | Not attempted | No |
| TikTok | tiktok.com/@scout2015/video/6718335390845095173 | Not attempted | No |
| Facebook | facebook.com/facebook/videos/10153231379946729/ | Not attempted | No |

Public .mp4 and .mov links have not been tested (only local copies and a local HTTP server).
The Wikimedia clip is Nigerian Sign Language, not ISL: it tests retrieval, not accuracy.

## Why the four platforms are not retrieved
No login-free official method that hands this app another person's video file was found in a
search of the platforms' developer documentation (search summaries, not a full legal review).
- YouTube: the API terms restrict downloading. https://developers.google.com/youtube/terms/developer-policies
- TikTok: the Display API returns metadata and embeds, with user authorisation.
  https://developers.tiktok.com/doc/display-api-overview/
- Instagram: media access needs an access token; oEmbed is for embedding.
  https://developers.facebook.com/docs/instagram-platform/reference/instagram-media
- Facebook: reading video through the Video API needs user or Page tokens and app review.
  https://developers.facebook.com/docs/video-api/guides/get-videos/

An owner-authorised login flow could be built later; this app does not ask for logins.
The official player is offered for viewing only; its frames are never read.
Players were seen to render for YouTube, Instagram and Facebook in an earlier layout; they were
not re-checked after moving into an expander. TikTok was blocked by this network.

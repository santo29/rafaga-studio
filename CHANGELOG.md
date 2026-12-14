# Changelog

All notable changes to Ráfaga Studio are documented in this file.

## 1.4.1 (2026-12-13)

### Added

- A Microsoft Store package. `instalador/msix.py` builds the `.msix` with Python and the libraries inside, so nothing
  has to be downloaded to install it. In that version your projects are saved in `Documents\Ráfaga Studio`, and the keys
  and settings in the app's private storage; nothing is written to the app folder, and updates come from the store.
  The installer version keeps everything in its `datos` folder, as before.
- "Report AI content" in "Privacy & legal", for offensive, illegal or harmful results.
- "Magic Shorts" asks you to confirm that the video is yours or that you have its author's permission.
- Ráfaga reviews its own work before delivering it, with your text AI if it can see images (Claude, ChatGPT or
  Gemini) and only with that one. It looks at each scene image before animating it (videos, ads, mini series
  and music videos) and at each photo of a design. If one is clearly wrong (not what was asked, stray letters,
  watermarks, deformed people, empty) and redrawing it is free, it is redrawn once with the fix and checked
  again; the first image is kept until the new one exists, and if the redraw fails it stays. If your image AI
  charges, nothing more is spent and the job's notes say which one. When an image carries your product, your
  photo or your characters on purpose, the review is told that they are there on purpose, so that their logo
  and letters are not taken for a fault. It also looks at a few frames of the finished video (an ad, with its
  closing card) and at the finished design, and what it sees goes to the notes (they are not redone on their
  own). Redoing a single shot of a mini series chapter is reviewed too. Each look is one more request to that
  AI, so jobs take somewhat longer. If that AI is out of credit or not answering, the job goes on unreviewed
  and its notes say so; the review never falls back to another AI. It costs a few cents of that AI per job and
  can be turned off in "AI keys" ("Review what I make with your AI before delivering it"). Jobs whose script
  or design comes from an agent connected by MCP are not reviewed: that agent was promised the app's text AI
  is not used. A mini series chapter written by an agent stays unreviewed when it is redone later.
- Mini series plan their saga. When the app writes the series bible, it also writes the plan of the first 6 to
  10 chapters (what happens in each and its twist). Every chapter the app writes knows which one of the plan
  it is, without getting ahead of the next ones or repeating what was already solved, and starts right where
  the previous one ended: it receives that chapter's last shots (who says what and what is seen), not only its
  summary. What you ask for a chapter comes before the plan. After the plan, the next chapter starts the next
  saga and the following ones continue it. With the free AI without a key, the request is shortened (fewer
  past chapters and only the nearby part of the plan) so that it fits. The plan is optional: if the AI does
  not write it, or its answer comes back cut off (the service says so, its JSON is left open, or the last
  chapter is unfinished; the free AI cuts long answers) or as a single text instead of one chapter per
  element, or the series was created before this version, chapters follow the story as before; a plan that is
  not used is mentioned in the notes. The plan keeps at most 12 chapters of 400 characters; anything beyond is
  not used, and the notes say so. An agent connected by MCP can send its own saga in the bible ("saga",
  optional, one chapter per element, at least 2; a single line of text is not used). When the agent writes a
  chapter's script itself, following the plan is up to the agent.
- The text of AI designs gets the same spelling pass as videos (free with Groq), without changing its words.

### Fixed

- Claude could give up on Ráfaga Studio with "connection timed out": the MCP server took 20 to 40 seconds to load on a
  busy PC, and Claude waits 30. Now it answers Claude's greeting in about a second and finishes loading afterwards.
- The installer brings the Microsoft Visual C++ libraries that the AI needs. On a PC without them, splitting a song into
  vocals and backing track failed, and transcribing could fail when Claude asked for it.
- When a YouTube link fails in "Magic Shorts" and the PC has no Node.js (YouTube usually requires it), the error says so
  besides its real reason.
- Uninstalling the app only removes its own connection to Claude, not the one of another copy of Ráfaga Studio.
- "Connect" also finds Claude Desktop when it was installed as a Windows package.
- In "Privacy & legal", links to a section of a document and to the project's forms did nothing.
- Opening the app no longer removes folders you put yourself in the video editor's projects folder: it only cleans up
  the ones the app left with nothing but its cache.
- Mini series: if putting a chapter together fails partway (after "Redo shot" or "Draw what's missing"), or the
  app is closed meanwhile, the chapter shows "Video not put together yet" and "Draw what's missing" finishes it
  without drawing again what is already drawn; a scene left half written is made again. It showed as ready with
  the old video, and only another redo (one more image) fixed it.
- Mini series: names were compared by their Latin letters only, so series and characters named in Japanese,
  Cyrillic or emojis were mixed up: asking for one series could open another (even with no name at all), and
  every such character took the look and voice of the last one. Now each one is itself and an exact title
  wins. When two series share a title, the error names their folders to pick one (before, the oldest opened).
- Mini series: "Draw what's missing" asks for the price of what is left in that chapter: the drawings it lacks
  and the paid clips of the shots that are not finished. It quoted 40 images every time, even with nothing left
  to draw. "Redo shot" also counts the clips and voices of shots an earlier redo left unfinished.
- The Director's voice chat said the microphone was muted while video editing recorded fine. It always used
  the microphone that was the Windows default when the app opened, and on a PC where that one (the laptop's)
  is muted while a headset is on, it never tried the headset. Now it uses the current Windows default
  microphone, and only if Windows has it muted it listens with another one that is not muted: first the one
  Windows uses for calls, then real microphones, and last an audio interface that Windows calls a line input.
  It skips the inputs it recognizes, by their name, as recording the PC's own sound (Stereo Mix, virtual
  cables like VB-Audio or Voicemeeter) and anything Windows lists as speakers or headphones: they would send
  to the chat whatever is playing on the PC. When it does not use the usual one it says which one next to "I'm
  listening", and if every microphone is muted it says so right away. A headset turned on or made the default
  after the app opened is found too, unless something is recording at that moment.
- The Recording booth's "Default microphone" follows the same rule, so it no longer records silence from a
  muted laptop microphone. A microphone picked in its list is kept by name (and, if two have the same name, by
  its place among them while both stay connected); if it is no longer connected, even if it was unplugged with
  the app open, the booth says so instead of recording from another one or showing an audio system error
  (unless the voice chat is listening at that very moment). If what fails is the audio output (there is
  nowhere to play the track), it says that instead of blaming the microphone. If everything is muted, the
  booth's message names its own button ("Record").
- Mini series chapters from the 100th on are listed in order: chapter 100 was listed between 10 and 11, and
  from chapter 101 on the summary of "what happened before" left it out.
- The tests no longer read `datos/claves.json` or `datos/ajustes.json` when the app was used from the source
  folder: 11 test files did, so their result could depend on the owner's keys and settings (internet was
  already blocked in the tests, so no key was sent anywhere).
  `pruebas/real.py`, the one test meant to use real services, works again: since the tests went offline it
  could not reach any service.

## 1.4.0 (2026-12-09)

Not published on its own: these changes reach everyone with 1.4.1.

### Changed

- "New conversation" with the Director no longer deletes the conversation you leave: it is kept whole, with
  keys and card numbers masked, in `datos/conversaciones/` on your PC, and the messages beyond the last 100
  go there too instead of being forgotten. If it can't be saved there, the conversation stays on screen and
  the studio says why, and messages that could not be moved there are loaded again the next time the app
  opens. Long messages are no longer cut to 6,000 characters when the app reopens. A card number or key
  stuck to a period ("...1111.Thanks") and JWT tokens are now masked as well. There is no screen yet to
  open old conversations inside the app.
- Ráfaga Studio now opens only once at a time. Opening it again while it is already open shows a message
  pointing to the taskbar instead of a second copy, because two copies saved over each other's Director
  conversation and other files in `datos/`. A copy whose window is closed but is still finishing work counts
  as open until it ends. A copy that closed abruptly does not block the next start, even if its lock file was
  left read-only.
- Closing the app with "Close anyway" while the Director is making a video no longer goes on to request, and
  pay for, the talking scenes still waiting in line. The ones already in progress (up to three) may still be
  charged.
- Closing the app while Create with AI, Ads, Music, Cartoons, Magic Shorts or the Recording booth is working
  now asks first. Before, it closed without asking and the job went on by itself, requesting and paying for
  what was left, and the app could not be opened again until it ended. If you close anyway, no further scene,
  paid request or fallback service is started. The window closes within about 10 seconds and the app can be opened
  again right away, instead of waiting for the work still in progress. Only a paid video already being made (Gemini
  Omni or Seedance) is left to end in the background, so that its copy at the service is deleted and its cost is
  recorded. What a paid service was already working on may still be charged. A recording in the booth is stopped
  and saved, as with "Stop".
- Your Modal cloud now animates up to three scenes of a video at the same time, while the voices and images of the
  next scenes are made. Before, each scene waited for the one before it: in two videos of 8 scenes made on
  2026-12-08, each scene took about 95 seconds in Modal, about 12 of the 15 minutes of each video. With three at a
  time that part should take about a third as long, but this has only been checked with a simulated Modal in the
  tests, not yet with a real video. Each extra Modal GPU pays its own start-up (about 40 s) and its last minute of
  waiting: around US$0.25 more of your Modal credit for a video of 8 scenes. Each clip still costs less than the
  US$0.35 the studio counts for it, so the monthly limit still keeps you inside the free credit. If Modal fails, the
  clips already on their way (up to three) still count in that limit, where before only one did, and the ones that
  arrive are used. If the video fails halfway for another reason, it first waits for the clips already sent to Modal
  (up to two), and the progress bar says so; how long depends on Modal. They count in that limit too. Only redoing a
  chapter in Series, which works in the same folder, uses them instead of asking for them again: in Create with AI,
  the Director and Ads, trying again makes a new video and asks Modal for its clips again. The video AI chosen for
  that job (for example "No animation") also holds for the clips made at the same time. With Kling or Seedance
  chosen to animate scenes, without Modal first in line, and in music videos, scenes are still animated one at a
  time.
- A chapter of a mini series made in Create with AI now follows the story. The request has to name the series the
  way its title begins and say chapter, episode, sequel, continue, "part 2" or mini series (in Spanish or English;
  in French and Portuguese the tests cover "chapitre", "capítulo" and "minissérie", not the French "suite"):
  "chapter 3 of El Señor del Bosque". A series is a group of your videos whose title begins with that name, as long
  as one of them was saved as a chapter (its title says chapter, or it was made with this version). A video made
  before this version whose title does not say chapter, like chapter 1 of "El Señor del Bosque", counts when the
  request puts the name right after a chapter number above 1 ("chapter 2 of El Señor del Bosque") or says "my mini
  series El Señor del Bosque"; "a new chapter of El Señor del Bosque" alone does not find it. A video with the
  series' name saved after its first numbered chapter that does not say chapter ("Samaná: 5 beaches") is not counted
  as one, nor is one where the word chapter is not right after the name or at the start ("El Faro: trailer of
  chapter 3"); if chapter 1 was made twice before chapter 2, the newer one counts. When the request names one series
  next to the word chapter and mentions the name of another of your series elsewhere ("chapter 3 of El Faro for my
  family", with a series called "Mi Familia"), the one next to the word chapter is followed. The script AI then gets
  the titles of the earlier chapters and what was narrated in each (without a voice, the text on screen), in order,
  and how the last one looked (its visual style and the description of its scenes). It is told to continue from
  there without repeating or contradicting it and to keep the same names and looks. Before, it only saw the title
  and the start of the request of your last works, and chapter 2 of "El Señor del Bosque" said that nobody had seen
  the guardian in a thousand years, when Tomás had met him in chapter 1. The chapter just before goes whole or, if
  it is long, shortened; in a long series the oldest chapters may arrive with their title only, or only as a count.
  Words like "followers", "part of my campaign", "a series of tips", "next script" or "Cap Cana" do not turn a video
  into a chapter, and a video titled "Name: …" is not a series by itself.
- The chapter number is the one the request names ("chapter 3", "the third episode", "chapter number 3"), also after
  naming one already made ("chapter 2 turned out great, now make the 3", "dale con el 3", "dale con el 3ro", "ahora
  haz el tercero en la playa"); "the next chapter", "now make the next one" or "dale con el siguiente" gives the one
  after the last. A loose number past that one ("ahora haz el 5" when there are two chapters, "haz el 100 de
  terror") also gives the next chapter. "Three chapters", "a 30 second episode", a date ("for December 25"), "the
  third character" (in Spanish or English), "2 or 3 characters" and an amount ("dale el 100% de terror", "haz el 50%
  de noche") are not numbers of a chapter, and "another chapter 2" is chapter 2 again. A request to redo one ("rehaz
  el capítulo 2 de El Faro, haz el tercero con barba", "redo chapter 2 of El Faro") keeps the chapter it names. A
  one-word series name ("El Faro") only counts next to the word chapter, part, continuation or series ("chapter 2 of
  El Faro", "El Faro part 2", "my mini series El Faro"). A request that starts one with a verb ("start a mini
  series…", "empieza una mini serie…") makes a new series, even when it mentions the next chapter or contains the
  name of one you have; "a mini series about…" or "a new mini series…" also does, unless it says to continue one
  ("continue my new mini series El Faro"). In such a request, "música continua", "a continuación", "un detective que
  sigue la pista" or "secuela de mi película favorita" do not continue anything.
- Each chapter is saved with its series and its number. Chapter 1 of a new mini series (when the request says "mini
  series", or "chapter 1" next to the word series) gets a title that starts with the name of the series, so that
  chapter 2 finds it; "chapter 1 of One Hundred Years of Solitude" is an ordinary video. If a request that says
  "mini series" asks for a later chapter or to continue one ("continue my mini series The Lost Dog") and its
  earlier chapters are not found, a note says so and the video is not saved as a chapter;
  without the words "mini series" ("chapter 4 of the Bible") it is an ordinary video, with no note. A note says the
  AI received what happened only when at least one earlier chapter's narration went with it.
- The Director is told to send a chapter of a mini series made as a video to Create with AI. No test checks that
  choice, and neither it nor the series memory has been tried with a real AI yet, only with a simulated one.
- An AI agent connected by MCP that writes its own script is told to read the earlier chapters' `guion.json` first.
- Privacy notice, version 14: for a chapter of a mini series, the script AI also gets the titles of the earlier
  chapters of that series, what was narrated in them and how the last one looked (about 5,000 characters at most). A
  line of a narration stays out when it gives a PIN or a password, a card, account or ID number, any other number of
  8 digits or more, also written with spaces, dashes or parentheses ("(809) 555-1234"), a key or code with its
  value, also with symbols ("my key is Perro2024", "Luna@2024", "use code 482190"), or the key of a wifi, an email
  or a card, in any order ("El wifi de la casa tiene clave mariposa"). It also stays out when the key and its value
  are split between scenes ("Mi PIN es." | "4821, y se fue."), in two or three pieces, with the period the studio
  puts at the end of each line, or with the value in the next scene's text on screen. A story's "secreto" or "la
  clave del enigma" goes, and so do dates ("12-05-2024"), ranges of years ("1939-1945") and figures with thousands
  points ("126.000.000 de habitantes").
- Known limits of the series memory, which this version ships with: the French "suite", "the sequel to El Faro", "el
  capítulo siguiente de El Faro" and misspelled numbers ("capitulo tre") with a one-word name give an ordinary
  video; so does "a new chapter of El Señor del Bosque" for a series saved before this version without the word
  chapter. A key made only of letters ("the key is mariposa"), or one named more than four words after the word key
  ("la clave de la caja fuerte del abuelo es 4821"), travels with the story; on the safe side, a line like "mi clave
  del éxito: la paciencia" or "el código 1492 abrió la puerta" stays out. A one-word name also matches a longer
  series that starts with it ("chapter 2 of El Faro del Norte" follows "El Faro"), and a request with the word
  episode or chapter that mentions a saved series of several words anywhere ("an episode about my family", with a
  series "Mi Familia") follows that series.

## 1.3.0 (2026-12-03)

### Changed

- The AI Director is always told that it has memory between sessions and what it keeps: your saved preferences,
  your brand and your last works. Before, when nothing was saved, it was not told about its memory at all and could
  answer that it had none. With a text AI key it sees that memory whole and can say what it remembers. Its last
  works now include songs and ads (with a product), next to the last videos with their request (designs and series
  still do not appear there). Works whose title can come from someone else (shorts, separated or recorded songs,
  music videos, ads without a product) stay out.
- With the free AI without a key, which only accepts short requests, the memory is still shortened to 600
  characters, and the Director sees it only while it is short (about 300 characters). When it does not fit, which
  happens soon once a brand or a couple of works are saved, it now goes out before any example and the Director is
  told so, and where you can see it. Before, it disappeared without a word.
- With the free AI without a key, when the Director's instructions do not fit, its examples go out one at a time,
  the least useful first. Before, going over the limit by a few characters removed all of them, and "make me a
  cartoon of a firefighter dog for TikTok" could end up in Design instead of Cartoons. In three runs with the free AI,
  no keys and nothing saved in the memory, that request went to Cartoons, and "make me another one like that but
  about volcanoes", after asking for a video of three facts about the sea, became the same kind of video about
  volcanoes, all three times.
- An AI agent connected by MCP is told that the studio has memory and reads it with `listar_opciones`, which now
  includes it (your saved preferences, your brand without the logo and your last works). Before, it only saw the
  saved preferences of one department, when it saved a new one. Titles and requests of your works that look like
  they contain a key, a password or a card number are left out of the memory. The memory is not sent at the start
  of every session, because Ráfaga is connected for every folder and chat, and Ráfaga Guardia's lock also blocks
  reading it.
- The Director is told that "another one like that but…" means keeping the previous job's tool and request and
  changing only the new part. Each step
  of the Director's summary now notes what it was asked (topic, format, type), after the files it made and without
  anything that looks like a file path, a key, a password or a card number. Each summary line is shortened on its
  own, so a long first step no longer hides the file of the second.
- When the Director answers a question or writes a text for you without using a tool, its answer can be up to 2,000
  characters (before: 600). Your next request sees that last answer whole, so you can ask for changes to it, and
  voice mode reads up to 2,000 characters of it without cutting a word.
- The "New chat" button explains that saved preferences and your projects stay. The "Studio memory" window
  says that the Director also uses your brand and your last works, which are not deleted there.
- The privacy notice now covers these changes, so the app shows it again.

## 1.2.0 (2026-11-26)

### Added

- Create with AI takes a song or track of yours as background music: it drops while the voice speaks and fades out at
  the end. The Director passes it when you attach a song and ask for a video with it in the background.
- Paid AI clips keep the sound they bring. Photo to video keeps the ambient sound of a Gemini clip, and in videos,
  ads and series, Kling clips with sound (its 3.0 Turbo model) keep it under the narration, lower while the voice
  speaks. Before, both were muted.
- Videos from Create with AI and series episodes end with a short fade to black and silence (ads with a closing card
  skip it, because the card follows).

### Changed

- The AI Director answers without any key: its instructions did not fit the free AI, which rejected every request. In
  a test of 29 typical requests with the free AI and no keys, it picked the right first step in 23 to 25 of them
  (before: none).
- With Claude, the Director's instructions stay the same in every step and request, so Claude reads them from its cache
  for an hour after its last use: faster and cheaper from the second step (the first step of each hour costs a little
  more, to store them).
- The Director does not run the same step with the same arguments twice in one request (except the next chapter of a
  series and the lists). When it gets the arguments wrong, the error tells it which ones are valid. Yes/no written as
  text and Python-style arguments are read correctly.
- Free images in Create with AI, ads and series episodes, and the character sheets of a series, are requested three at
  a time instead of one by one. Paid images keep going one by one, so a job that fails midway does not pay for unused
  images. Music videos, Design and a Pollinations account with its key still go one by one.
- The free text AI waits only what the service asks for (it now allows one reply every 45 seconds and says when to
  retry), instead of a fixed wait after each refusal. Without keys, Director steps that come right after another reply
  take close to a minute each. OpenAI and Gemini think less on each Director step, and the OpenAI-compatible client
  has a time limit.
- A free image service (Cloudflare or Hugging Face) that ran out of today's quota is tried last for the next hour
  instead of first.
- Ads: the web research has a 150-second limit, trimmed scenes keep the call to action and narration is never cut
  mid-word. If AI video fails in one ad variant, the next variants do not wait for it again.
- Shorts, ads and music videos check the format before downloading or spending anything.
- A series is found by part of its title, and characters are recognized even with different accents or capital letters.

## 1.1.0 (2026-11-03)

### Added

- Choose your voice on every job: when you have ElevenLabs, the studio asks before narrating a video, an ad or a series
  whether to use the free voice or ElevenLabs, with the cost. In AI keys, "Narration voice" keeps one voice fixed.
- Auto-place in the video: write the voice-over in the editor's Audio panel and each sentence lands on its scene, as a
  separate clip you can move or undo. Before any part of your video leaves your PC, it asks for permission on every job.
  The voice-over text goes to the voice service, as in any narration.
- The AI Director now sees your studio settings: which services are connected, what each job would use and which ones are
  not responding, so it can answer questions such as "which voice am I using?". That summary never includes your keys,
  your file paths or your YouTube account.

### Changed

- Paid images and songs now show their maximum cost and ask first from every page, as they already did in the Director.
- Paid narration is not paid twice: redoing a chapter or a shot, or repeating Auto-place, only pays for what is missing.
  If ElevenLabs fails midway, the job continues with the free voice and tells you.
- Text written for a paid voice stays within the budget quoted before you accept.
- The privacy notice now covers these features, so the app shows it again.

### Fixed

- A path written by the AI as a tool name can no longer grant access to that file in the next request.
- With the studio locked, shorts and subtitles through the Director run for free on your PC instead of being refused.
- When a free text AI rejects a request as too large, the studio tries your next free text AI instead of failing.

## 1.0.0 (2026-11-02)

First public release.

### Added

- AI Director: plans and runs complete jobs from a text or voice request, in a full-page chat with visible attachments
  and results.
- Create with AI: prompt to finished video with AI motion, voice-over, subtitles and a studio finish.
- Photo to video, with a choice of camera moves.
- Design, Video editor, Magic Shorts, Ads, Music, Recording booth, Cartoons, Viral niches and Publish.
- AI avatar in the video editor (beta).
- One key box that recognizes each service, encrypted key storage and a connection checker.
- Support for 15 AI services, including Modal, Gemini, Kling and Seedance.
- MCP server with 17 tools for Claude and other agents.
- Ráfaga Guardia: logs what the app blocks, checks the integrity of its code and can lock sensitive features.
- Windows installer, and an interface in English, Spanish, Portuguese and French.

### Changed

- The project is now free software under the GNU GPL-3.0.

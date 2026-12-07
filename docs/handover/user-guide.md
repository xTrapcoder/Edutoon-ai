# Using EduToon AI

EduToon AI turns your material into a narrated explainer video. You stay in control: you choose the
topics and you approve the script before any video is made.

## Opening the application

Open <http://localhost:3000> (or the address your administrator gave you).

- **Company sign-in switched on:** sign in with the account you were invited with. There is no
  open registration; ask your administrator for an invitation.
- **Single-computer installation without sign-in:** the dashboard opens straight away. Your
  projects belong to this browser: clearing its data, or using another browser, starts empty.

## Your first video

1. Select **Create project**.
2. Choose where the lesson comes from:

   | Choice                  | What to give                        | Good to know                                                                         |
   | ----------------------- | ----------------------------------- | ------------------------------------------------------------------------------------ |
   | PDF -> Video            | a PDF, up to 50 pages and 50 MB     | scanned pages are read automatically                                                 |
   | Keywords -> Video       | topic names                         | there is no document, so the lesson is the AI model's general knowledge, and says so |
   | PDF + Keywords -> Video | a PDF and the topics you care about | a keyword the PDF never mentions is left out and named                               |
   | Paste text -> Video     | 300 to 200,000 characters           | checked against your text only                                                       |

3. Settings: **language** (English (India) or English (UK)), **shape** (horizontal for screens,
   vertical for phones) and **length** (1 to 10 minutes).
4. **Topics:** select _Find topics_, then accept the ones the lesson should cover and reject the rest.
5. **Claims:** the facts taken from your material, each with the passage that supports it.
6. **Script:** it is a draft. Before approving, you must compare it with your original source (see
   [Required review](#required-review-before-teaching-or-training-use)). Check the topic-coverage
   report too: it names topics left out and why.
7. **Narration:** generate it and listen.
8. **Storyboard:** generate the scenes and look through them.
9. **Video:** _Render preview_ makes a small quick copy; _Final_ makes the 1280 x 720 (or 720 x 1280)
   version. Play it in the page, then download it. Watch and listen to all of it before anyone uses
   it.

Generating takes a while: on the test computer a short lesson needs roughly 10 to 30 minutes, mostly
writing the script and the storyboard. You may close the page; the work continues while the
application is running. Make one video at a time on one computer.

## Required review before teaching or training use

A generated script or video is a **review-required draft, not verified educational content**. Before
a generated video is used for teaching or employee training, a human reviewer must compare the
generated script against the original source. The automatic checks can lose real information and let
unsupported statements through. Comparing the source with the script in Script Studio is a
**required step before approval**; the software does not enforce it.

- Open your original source beside Script Studio. The **Claims** page shows the passage behind each
  claim.
- Check factual correctness, dates and numbers, conditions and qualifications, negations and
  opposite statements ("not", "raises" against "lowers"), places and other associations (is each
  fact attached to the right subject?) and anything the source does not say. Look for important
  things that are missing.
- If something is wrong, do not approve: select _Write a new version_ and review again. The button
  is not offered once a script is approved.
- Watch and listen to the finished video, and record who reviewed it and when.

The full procedure is in
[operations.md](operations.md#human-review-is-required-before-any-teaching-or-training-use).

## Choosing the voice

The voice follows the project's language: **English (India)** is narrated by an Indian-English
voice, **English (UK)** by a British voice. One is never substituted for the other: if a voice is
missing, narration stops and says so. To change the voice, change the language in the project's
settings and generate the narration again.

## Rules that explain most surprises

- One project makes one video of at most 10 minutes; a PDF is never split.
- The length you ask for is approximate: a video can be shorter or longer. If your material
  supports less, the lesson is shorter; give more material for a longer one.
- Running the same material again can give different topics and a different number of sections.
- Keywords: at most 6 words each. A Keywords-only script holds at most 500 words (about 3.5 minutes).

## When something goes wrong

| What you see                                        | What to do                                                                                                              |
| --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| A step waits and the page says no worker is running | Ask for the application to be started again (`scripts\start-edutoon.ps1`)                                               |
| "Your session has ended"                            | Sign in again                                                                                                           |
| A PDF is refused                                    | More than 50 pages or 50 MB, protected, or no readable text; the message says which                                     |
| Script refused: not enough evidence                 | Shorten the target length, accept more topics or add material                                                           |
| A job failed                                        | Read the message on the page and select _Try again_. If it repeats, send the message and the time to your administrator |
| The page seems frozen after you switched tabs       | Reload it                                                                                                               |
| No sound                                            | Check the player's volume and the computer's output device                                                              |

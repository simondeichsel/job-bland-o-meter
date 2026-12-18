# Presentation: Job Bland-o-Meter

Final presentation, Friday 2026-12-18 (5–7 minutes).

- **Slides (PDF):** [slides.pdf](slides.pdf), 21 pages, 1920 × 1080
- **Live, editable deck:** https://claude.ai/artifact/RVUTcfg2wAwPTLMiHTM4Cs
- **Website shown in the demo:** https://simondeichsel.github.io/job-bland-o-meter/

Slides 1–16 are the talk. Slides 17–21 are backup slides for questions.

Below: each slide's title and the speaker notes, word for word from the deck.

## 1. Is this job ad worth reading?
*Ironhack AI Consulting · Simon Deichsel*

Use case: job seekers decide quickly whether a job ad has interesting details. Problem: many ads are generic, so it’s hard to decide what to read. Market: job boards such as StepStone, to make the job hunt more efficient. Pipeline: Arbeitnow API feeds ads to the LLM, which tags every sentence as specific or generic; code checks the answer and computes the score; results land in a Google Sheet via the Sheets API. The score says how much an ad lets you decide, not whether the job is good. It works end to end.

## 2. Four steps. One question for the AI.
*How it works*

About 40 seconds. Say it slowly. Step one: the tool fetches the newest job ads from a free job-board API called Arbeitnow. Step two: code cuts each ad into numbered sentences. The AI doesn't decide what a sentence is. Step three, the only AI step: the AI looks at every sentence and marks it specific or generic. That's all it does. Step four: code counts the marks, computes a score and a label, and writes one row per ad to a Google Sheet. So: the AI answers one small question per sentence, and code does everything else. That makes it checkable: every answer can be tested by code.

## 3. For every sentence, the AI asks:
*The metric, part 1: the question*

About 40 seconds. This is the whole idea in one question. For every sentence, the AI asks: could you have guessed this from the company name and the job title? If not, it's specific. Example: "You'll work side by side with our founder and CEO, Steven Moore." You couldn't have guessed that, so it's specific. "You'll thrive in ambiguity and create clarity for the teams around you": that's in every product job ad, so it's generic. Headings, legal text and "how to apply" are admin and don't count either way.

## 4. Score = share of specific sentences
*The metric, part 2: the score*

About 40 seconds. Code turns the marks into one number: specific sentences divided by specific plus generic plus five. Two examples, both real ads you will see again in the demo. Bowatt, a Founding PM role: 31 specific, 49 generic, score 36, clear. Numan, a Senior PM role: 12 specific, 42 generic, score 20, vague. The plus five is a small correction: without it, a very short ad with two good lines would beat a long, detailed one. The labels: under 25 is vague, 25 to 34 some details, 35 and up clear. These thresholds were fitted on Cohere's scores; another model scores higher, so with another model you'd rank instead of label.

## 5. Try it yourself
*Demo*

About 1 minute. Option one, the website: type a field like product management and a country, it finds 10 ads including similar job titles and labels them. Visitors bring their own Cohere or OpenRouter key; 'Show an example' works without a key. Option two, the terminal: python -m src.integration --demo. It runs the real pipeline on 7 real ads with answers Cohere gave earlier, so no key and no cost. Point at one clear and one vague ad: Bowatt clear 36 with the salary quoted; Numan vague 20. 13 quotes failed the word-for-word check and were removed, but the ads were still written. If anything fails live: this slide shows the same result.

## 6. Two APIs, one hard part
*Workflow*

About 40 seconds. The source was easy: Arbeitnow is public and needs no key. Code pages through the results, retries twice, keeps product roles in Germany or remote, and skips ads that are already in the sheet. The destination was the hard part. Google Sheets doesn't take a simple API key for writing. You create a Cloud project, turn on the Sheets API, create a service account, which is a robot user with its own email address, download its JSON key and keep it outside the repository, and then share the sheet with the robot's email. The usual Google login needs a browser, which a script doesn't have. I got stuck on it: the key didn't come as a file at first, and when the sheet isn't shared the error just says "not found". So the code now turns that into a clear error code and message instead of a crash.

## 7. Seven ideas we tried and dropped
*How we got here*

About 15 seconds. The sentence count wasn't my first idea. Here are seven ideas I tried and dropped, one slide each. None of them clearly beat the simple sentence count. If time is short: show this slide, then jump to idea 7.

## 8. Count the facts in each ad
*Dropped idea 1 of 7*

About 25 seconds. My first version counted facts: is there a salary, a tools list, a team, a hiring process? It agreed with my own label on only 1 of 10 ads, because every ad came out on top. A fact being present doesn't make an ad specific: phrases like '0-to-1' or 'human oversight' passed as facts. I kept the quoted facts as extra columns in the sheet, checked word for word.

## 9. Compare each ad with other ads
*Dropped idea 2 of 7*

About 20 seconds. Idea two needed no AI at all: if a phrase appears in many other companies' ads, it's probably generic. I checked 2,650 ads. It mostly found the job board's own footer and equal-opportunity text, and it didn't match my labels. Repeated text isn't the same as vague text.

## 10. Let the AI grade the whole ad
*Dropped idea 3 of 7*

About 25 seconds. Idea three: let the AI grade the ad on five criteria, zero to two each, with quotes. The grades were generous, and when I made the rules stricter, the grades went up, not down. Against my labels the rank agreement was about 0.1; the sentence tags reached about 0.7. Lesson: AI grading is generous; small yes-or-no decisions per sentence work better.

## 11. First, I measured myself
*How I tested ideas 4 to 7*

About 45 seconds. Before testing more ideas, I asked: is the tool bad, or am I inconsistent? I relabelled the same 20 ads a day later and gave the same label only 9 times. Then I compared 30 pairs of ads: which tells you more? My own labels agree with my own pair choices 77% of the time. That's the realistic ceiling. The sentence tags get 70%, close to it. The AI is stable: 95% of tags identical over three runs. I wrote the rule down beforehand: a new idea must beat 70% by 12 points, because with 24 usable pairs a few points are noise. The next four ideas were tested this way.

## 12. One overall score, 0 to 10
*Dropped idea 4 of 7*

About 15 seconds. Idea four is the obvious one: just ask the AI for a score from 0 to 10. It agreed with my pair choices 58% of the time; the sentence tags reach 70%.

## 13. Ask “which of these two ads?”
*Dropped idea 5 of 7*

About 20 seconds. Idea five: show the AI two ads and ask which tells you more. That's exactly what I did as a human, so it sounded perfect. 56%. And when I swapped the two ads, the AI changed its answer in 9 of 30 pairs. The order decided, not the content.

## 14. An 8-question checklist
*Dropped idea 6 of 7*

About 20 seconds. Idea six was a checklist of eight questions. It got 71%, the sentence tags 70%. That's a tie. I had written down beforehand: a new method must win by 12 points, because with 24 pairs a few points are noise. So the simpler method stays.

## 15. Count company facts as specific too
*Dropped idea 7 of 7*

About 30 seconds. The last idea came from my own sentence marks: I had marked hard company facts as specific, like a Nasdaq listing or 1,500 employees. So I tested counting them. The tool then agreed with more of my single sentences, 47 to 52 of 64, but ranked whole ads worse: 0.78 down to 0.49. The reason: company facts are the same for every job at that company, so a bland job description can hide behind them. Specific isn't the same as relevant. The score measures the job, not the employer.

## 16. Clear doesn’t mean good
*Limits and next steps*

About 30 seconds. The main limit: the label thresholds belong to Cohere. gpt-5.5 ranks the ads almost the same way, but scores higher, so only 6 of 20 labels match. With another model, use the score for ranking, not the label. The sample is small, 20 ads, and the thresholds were fitted on them. And my own judgement is noisy. Next: a fresh blind set, thresholds per model or a ranking instead of labels, and more job boards than Arbeitnow. The website is live; the link is on the slide. Closing line: clear doesn't mean good. A clear ad gives you a fast yes or a fast no. The tool doesn't tell you if a job is good. It tells you how much the ad will tell you.

## 17. Code around one LLM call (backup)
*Architecture*

Two systems and one LLM step. The Arbeitnow API delivers live job ads; code keeps product roles in Germany or remote, checks the required fields and turns the HTML into text. Code then splits the text into numbered sentences, so the LLM cannot choose its own units. The LLM (Cohere, or gpt-5.5 via OpenRouter; the demo uses recorded Cohere answers) does two narrow things: it tags every sentence as specific, generic or admin, and it quotes facts such as salary. Specific means: it says something about this job that you could not guess from the company and the title. Code checks the answer: every quote must appear word for word in the ad, otherwise that fact is removed. Code counts the tags and computes the score, specific divided by specific plus generic plus 5, and the label. The row is validated right before it is written to Google Sheets. Every run leaves an evidence file per ad, and every failure has a named error code. How "specific" is judged, and how I tested that judgement, comes next.

## 18. One job per module (backup)
*Modules*

About 20 seconds. Small Python files in a fixed pipeline: the program decides what happens next, not the LLM. Each file has one job, and the pipeline order is fixed in code. Fetch: the Arbeitnow client, the Germany-or-remote rule, and input checks that turn HTML into text. Prepare: code splits the text into numbered sentences, so the LLM can't choose its own units. Ask the LLM: one prompt in one file, four providers behind the same interface, including a replay provider for the demo. Its answer is checked in llm_validation. Score and write: code counts the tags, computes score and label, validates the row right before writing, and leaves an evidence file per ad. Every failure has one of 15 named error codes. 170 tests run offline.

## 19. The LLM tags, code decides (backup)
*Judging*

About 50 seconds. The LLM gets the ad as numbered sentences and answers one question per sentence: could you have guessed this from the company and the job title? "Side by side with the founder and CEO" is specific. "You'll thrive in ambiguity" could be in any ad, so it's generic. Job-board footers and legal text are admin and don't count. The LLM also quotes facts like the salary. Then code takes over. Every quote must appear word for word in the ad. A salary must contain a number and a pay word, so "€50,000 marketing budget" doesn't pass as a salary. Code counts the tags and computes the score: specific divided by specific plus generic plus 5. The plus 5 keeps a very short ad from scoring high with two good lines. Numan: 12 specific, 42 generic, score 20, vague. The thresholds were fitted on Cohere's scores, and the demo uses Cohere.

## 20. What three rounds of testing taught me (backup)
*Learnings*

About 40 seconds; pick two or three. One: decide what you measure before you measure. My first labels were really "do I want this job?", not "how specific is this ad?". Two: write the rules down before the test. The numbers on the ads I designed with looked great and shrank on fresh ads. Three: measure the judge, not only the tool. Four: an LLM is better at small, checkable decisions than at big holistic ones. Five: the ranking is the same with another model, the thresholds are not: they belong to one model. Six: keep the LLM narrow and let code decide.

## 21. Specific isn’t the same as relevant. (backup)
*The last test*

About 30 seconds. My sentence marks showed that I count hard company facts as specific, like a Nasdaq listing or 1,500 employees. So I tested that. The tool then agreed with more of my single sentences, 47 to 52 of 64, but ranked whole ads worse: rank agreement fell from 0.78 to 0.49, and the average score jumped from 26 to 41. The reason: company facts are the same for every job at that company, so a bland job description can hide behind them. Specific isn't the same as relevant. The score measures the job, not the employer. Honest caveat: this test came after I had seen the data.

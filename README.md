# Into the Unknown

A team project for the "Ambition for Korea" hackathon, October 2026.
[Live demo](https://into-the-unknown-korea.vercel.app)

It de-identifies psychotherapy transcripts so that they can be used to train and
test AI, then tries to re-identify the client to see whether that worked.

Masking names and dates is not enough. A job, a town and a family event can
together point to one person. Heavy masking also removes the clinical details
that make a transcript useful.

## How it works

1. **Mask.** Microsoft Presidio, with its default settings, replaces names,
   numbers and dates with tags.
2. **Rewrite.** Claude writes a de-identification sheet once, from the full
   transcript. It then rewrites the transcript eight turns at a time from that
   sheet and the masked text.
3. **Attack.** A second model is given ten profiles and tries to pick the real
   client. A random guess is right 10% of the time.
4. **Score.** Rules and model judges check direct identifiers, clinical facts and
   the HIPAA Safe Harbor categories.

## Recorded results

Three synthetic sessions, written to be hard to anonymise. There is no real
patient data in this repository.

| Session | Attacker picks the client: original | After masking | After rewrite | Clinical facts kept |
|---|---|---|---|---|
| Night-shift ER charge nurse | 62% | 90% | 12% | 95% |
| 16-year-old school wrestler | 90% | 57% | 11% | 93% |
| 93-year-old veteran | 96% | 92% | 31% | 89% |

After the rewrite, no labelled direct identifier was left in any session, and all
three passed the 8 Safe Harbor categories that the pipeline checks.

The veteran is still three times easier to pick out than chance. Rare
combinations, such as a very old age, are the hardest to hide.

The numbers come from [`data/examples.jsonl`](data/examples.jsonl).

## Limits

- Three synthetic sessions show how the method behaves. They do not prove that it
  works on real transcripts.
- The Safe Harbor result is an automated check, not a legal opinion or a
  compliance claim.
- The public demo replays recorded output. It does not run the pipeline.

## Run it

The web app, with the recorded results:

```bash
npm ci
npm test
npm run dev
```

The pipeline tests, with no API keys or network calls:

```bash
cd pipeline
uv run --python 3.12 --extra dev pytest -q
```

A live pipeline run needs API keys. See [`pipeline/README.md`](pipeline/README.md)
(in Korean).

## Team

Jinah Yoo, Sun Hwang, 박성우 and Changhoon Lee.

The decoy profiles come from NVIDIA's
[Nemotron-Personas-USA](https://huggingface.co/datasets/nvidia/Nemotron-Personas-USA),
CC BY 4.0.

# Neuro scorer (optional, experimental)

A small service that sends a video through [TRIBE v2](https://github.com/facebookresearch/tribev2),
a research model from Meta that predicts how the brain responds to video, sound and speech.
Postwell turns that into a simple attention curve so you can see where a video holds people and
where it loses them.

Read this before using it:

- **Non-commercial only.** TRIBE v2 is released under CC BY-NC 4.0. You can use it for
  research and personal testing, not to sell a service.
- **It needs a GPU** with about 16 GB of memory or more. It will not run on free web hosting.
  Google Colab or Kaggle notebooks with a free GPU can work for testing.
- **It is a rough signal.** The model predicts an average brain response. A high score does
  not mean more views. Use it next to your real stats, not instead of them.
- **It is untested in this repo.** The scoring code follows the model's published example, but
  it has not been run end to end here. Expect to fix small things on first run.
- Some parts of TRIBE v2 download other models from Hugging Face. If a download asks for
  access, accept that model's terms on Hugging Face and set `HF_TOKEN`.

## Run it

```bash
docker build -t postwell-neuro .
docker run --gpus all -p 8100:8100 -e HF_TOKEN=your_token postwell-neuro
```

Then set this on the Postwell server and restart it:

```
NEURO_SCORER_URL=http://your-gpu-machine:8100
```

The Content studio page then shows a "Video attention check" tab.

## What it returns

`POST /score-file` (upload) or `POST /score` (`{"video_url": "..."}`) returns:

```json
{
  "curve": [{"t": 0.0, "score": 72.5}, {"t": 1.0, "score": 64.1}],
  "peaks": [...], "drops": [{"t": 7.0, "change": -24.3}],
  "opening": 70.2, "average": 55.0,
  "summary": "Strong opening: the first seconds score above the rest of the video."
}
```

The score is the overall strength of the predicted cortical response at each moment, scaled
from 0 to 100 within the same video, shifted back about 5 seconds for the delay in brain
signals. It compares parts of one video with each other. Do not compare scores across videos.

<div align="center">

<img src="docs/assets/logo.png" alt="ModelSleuth" width="112" height="112" />

# ModelSleuth

**Is your API really serving the model you chose?**

Fingerprint LLM APIs from a small set of answers.

[![Free online detection](https://img.shields.io/badge/Free_online_detection-modelsleuth.site-3168f6)](https://modelsleuth.site)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-22c55e)](LICENSE)

[Documentation](docs/README.md) · [Method](docs/method.md) · [Community](#build-it-together) · [中文](README.md)

</div>

---

https://github.com/user-attachments/assets/22eae703-0969-4221-9e0c-c470a6032046

## Overview

ModelSleuth fingerprints LLM APIs through selection and ranking preferences. It combines evidence across probes to compare candidate models and help investigate model substitution and misleading API labels.

**[Free online detection · modelsleuth.site](https://modelsleuth.site)**: bring your API key and run a 10-probe comparison, with no installation or reference collection. The detection service is free; API requests consume your own credit.

Collection, training, detection, evaluation, and calibration code are open source. The website's production probes and reference bank remain private to reduce probe recognition, hardcoded responses, and selective routing. This repository includes one example probe and supports building your own extensible suite.

## Features

- **An open-ended probe library.** Add probes, expand option sets, and configure selection lengths to grow your own fingerprinting suite.
- **Flexible probe design.** Customize content, wording, option sets, and selection lengths. Combine different designs in one suite and explore new distinguishing signals.
- **Predictable detection requests.** One answer per probe scores the full bank. The probe count determines API requests; the full candidate bank is scored locally.
- **Rich signals from each answer.** Capture multiple choices and their order, fit ranking distributions, and combine evidence across probes.
- **Multiple provider ecosystems.** Uses visible text output and supports OpenAI Chat Completions, Responses, Anthropic Messages, Gemini, OpenRouter, and compatible gateways, including SSE.
- **A complete workflow.** Independent collection, extraction, training, detection, evaluation, and calibration commands, with bounded retries, rate limiting, checkpoints, and resumable collection.
- **Results you can inspect.** Candidate distributions, per-probe scores, confusion matrices, and optional calibration help diagnose difficult candidates and refine your suite.

Experiments found **10 probes with 8 references per model per probe** to be an effective starting point. Use more references for confidence calibration and validate on independently collected test responses.

## Quick start

Python 3.10+; run from the repository root:

~~~bash
python -m pip install -e .
sleuth demo --suite examples/suite.json --output-dir artifacts/demo
~~~

Run the synthetic demo to explore training, evaluation, and calibration artifacts. One example probe is included to illustrate the format; prepare your own suite and model references for detection.

## Workflow

Prepare a suite and API configurations, then collect at least two trusted models:

~~~bash
export MODEL_API_KEY='YOUR_API_KEY'
sleuth collect --suite private/suite.json --config private/model-a.json --name model-a --repeats 8 --output-dir artifacts/refs
sleuth collect --suite private/suite.json --config private/model-b.json --name model-b --repeats 8 --output-dir artifacts/refs
sleuth train --suite private/suite.json --refs 'artifacts/refs/*.json' --output artifacts/bank.json
sleuth detect --bank artifacts/bank.json --config private/target.json --output-dir artifacts/check-01
~~~

API templates in [examples](examples) use medium reasoning. See the [workflow](docs/workflow.md), [API configuration](docs/api.md), [method](docs/method.md), and [calibration](docs/calibration.md) guides for details. Build your own probe library and model references for your detection needs.

## Interpreting results

Detection compares enrolled candidates. Unseen models are also assigned to existing candidates. Probabilities describe relative behavioral matches; validate separately when providers or inference settings differ. Endpoints can inspect probes, so selective routing can affect results.

## Build it together

Help cover more models, explore more discriminative probes, and validate detection across providers and reasoning settings. Contributions can include trusted model sampling, repeated checks, difficult cases, probe design, API integrations, statistical methods, and documentation. Share the models and use cases you would like supported next, and help improve the probe library, reference fingerprints, and detection tools.

**QQ group: 1083047421.** Scan the code or search the group number to join.

<img src="docs/assets/qq-group.jpg" alt="ModelSleuth project QQ group QR code, group number 1083047421" width="260" />

Find it useful? Give ModelSleuth a **Star** to help others discover it.

## Acknowledgments

[lm-detector](https://github.com/Ikaleio/lm-detector) · [ModelTrace](https://github.com/xqy2006/ModelTrace)

## License

[MIT](LICENSE) · [Contributing](CONTRIBUTING.md)

## Star History

<a href="https://www.star-history.com/#cenji630/ModelSleuth&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date&amp;theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date" />
    <img alt="ModelSleuth Star History" src="https://api.star-history.com/chart?repos=cenji630/ModelSleuth&amp;type=date" width="800" />
  </picture>
</a>

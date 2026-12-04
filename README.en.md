# ModelSleuth

**Let the answers speak for the model.**

Identify LLM API responses through behavioral fingerprints. Collect references from trusted endpoints, then compare a target using a small set of selection and ranking probes. Get a probability distribution across your entire candidate bank in one run.

**An open-ended probe library. Diverse probe types. Model fingerprints from a few answers.**

[Try it online](https://modelsleuth.site) · [中文](README.md) · [Documentation](docs/README.md) · [Community](#build-it-together)

## Try ModelSleuth online

**[modelsleuth.site →](https://modelsleuth.site)**

No installation or reference collection needed. Enter your API endpoint and key, choose a model, and compare its answers across 10 probes against the enrolled reference bank. Follow progress live, check whether the behavior matches the advertised model, and explore community detection records by endpoint address.

The website is free to use. Requests consume your own API credit; review the estimated cost before submitting.

**Open methods, private detection probes.** This repository includes collection, answer extraction, training, detection, evaluation, and calibration code, plus one example probe. The website's production probes and reference fingerprints remain private to reduce advance probe harvesting, hardcoded responses, and selective routing. An endpoint can still inspect incoming requests; keeping probes private does not eliminate evasion.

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

**More model coverage. Better evidence for every detection.**

Help us expand the reference bank, explore more informative probes, and validate behavior across real API environments:

- **Expand references:** support sampling from trusted official sources to cover more models and versions.
- **Validate independently:** share repeated checks, difficult model pairs, and differences across providers or reasoning settings.
- **Improve probes and tooling:** contribute ideas for distinguishing signals, probability calibration, API compatibility, and usability.

Users, developers, and model enthusiasts are welcome in the **ModelSleuth project QQ group**. Discuss results, suggest improvements, or coordinate reference collection with the maintainers. Keep API keys and other credentials out of feedback; coordinate private probes and raw references directly with maintainers.

**QQ group: 1083047421.** Scan the code or search the group number in QQ.

<img src="docs/assets/qq-group.jpg" alt="ModelSleuth project QQ group QR code, group number 1083047421" width="320" />

You can also visit the [website's community section](https://modelsleuth.site/about#community). If you find ModelSleuth useful, give it a **Star** to help others discover it.

## Acknowledgments

[lm-detector](https://github.com/Ikaleio/lm-detector) · [ModelTrace](https://github.com/xqy2006/ModelTrace)

## License

[MIT](LICENSE) · [Contributing](CONTRIBUTING.md)

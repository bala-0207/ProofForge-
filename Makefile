RUN_DIR ?= runs/live

.PHONY: doctor test e2e demo live quick board report

doctor:
	taskforge doctor

test:
	pytest tests -q

e2e:
	TF_E2E=1 pytest tests/e2e -q -s

demo:
	taskforge --llm-mode replay --run-dir runs/demo run-all

live:
	taskforge --llm-mode live --run-dir runs/live run-all

quick:
	taskforge --llm-mode live --run-dir runs/quick run-all --count 4 --k 2 --out-dir runs/quick/out

board:
	taskforge --run-dir $(RUN_DIR) board

report:
	taskforge --run-dir $(RUN_DIR) report

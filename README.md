> 本地环境准备见 [RUNNING.md](RUNNING.md)。当前执行环境不提供 Docker，不要先尝试 `docker compose`。

# 本地植物目录检索质检单

苗圃目录编辑用它处理植物检索金标查询组，取得可打印的目录上线签批单。保留俗名歧义和苗木地区多解，比较版本前后的倒排命中、倒数排名和禁售误召回。

## 启动与演示

```bash
docker compose up -d --build --wait
docker compose exec -T app python -m garden_eval.cli sign-catalog --summary
docker compose exec -T app python -m garden_eval.cli sign-catalog --case exception --summary
docker compose exec -T app python -m garden_eval.cli inspect query_cards
docker compose exec -T app pytest -q
```

- 接口文档 `http://127.0.0.1:18272/docs`
- 工作台 `http://127.0.0.1:18272/`

调用 `/api/scenarios/regular` 或 `/api/scenarios/exception` 取业务单据，将其中的 `values` 原样 POST 到 `/api/run`。单独执行阶段时，可在接口文档里查看阶段契约。

复测工单台 `/api/retest_desk/inspect` 给排序退步的查询按班次名额派单：跌出首屏的急单优先，连续未派单的苗区保底，同名异区各自结单，索引改首屏则旧结论失效，同班重跑不重复占名额。示例输入见 `sample_data/retest_desk.json`，可用 `python -m garden_eval.cli inspect retest_desk --input sample_data/retest_desk.json` 试算。

CLI 的 `--input` 支持 JSON 文件与标准输入 `-`。`--stop-at` 可以在任一阶段停算。可将完整输出保存到文件，再执行 `verify <决策单路径> --input <原单据路径>` 核对。

[业务规格](docs/SPEC.md)

# 检索点 · 职教实训电子备品共容孔位估计

梧台职教电子实训室有两名指导老师与一名库管。旧台账 `实验导轨备品移交流.xlsx` 仅按“通用件”标记模块。新旧导轨看似孔距一致，多个偏差联动却无法靠单列过滤；实测负载和实际装孔回执时常没有附入移交。检索点维护导轨、零件几何、实际装载和单一物理备品的交割轨迹。示例为模拟指导老师实训记录。

## 启动和权限

```bash
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl -fsS http://localhost:18647/health
```

Nginx 18647、FastAPI 19647、PostgreSQL 18147，加 Python worker、Redis 五服务。OpenAPI 居 `/openapi.json`，业务模块在 `backend/domain/`，表约束在 `backend/migrations/`。本机可装依赖配置 `PROJECT_ID`、`DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`，运行 `uvicorn main:app` 和 `python -m core.queue_worker`。seed 提供新旧导轨、四块用例库存和 50 个合格孔位残差。MIT License。

通过 `/auth/login` 取 JWT Bearer。主管 `admin / admin-wangxu-demo` 建资产和签交割，实训员 `operator / operator-wangxu-demo` 排候选和录现场陪检，观察员 `viewer / viewer-wangxu-demo` 核对估算与移交。

## 实训练习

1. 08:30 查看 `RAIL-RED` 的新型导轨所需几何和 8 单位负载。
2. 08:45 worker 用 50 个合格残差拟合三维协方差，给实物库存排序。
3. 09:00 挑孔位合适但序代为旧型的 `MOD-OLD`，创建拟装申请。
4. 09:15 尝试交割，申请因缺实体试装及陪检证据被阻止。
5. 09:30 登记实物序列、陪检负载和适配片回执。缺适配或实测超限时退回。
6. 09:45 主管核对独立操作者与签发事件，冻结备品出库。
7. 10:00 候选更新后已交割序列不再可领。

## 样本批次撤回

量具未调零等事故按编号批次撤回孔位样本：主管 `POST /sample-withdrawals`，传 `batch_code`（或 `sample_codes` 列表），撤回记录可用 `GET /sample-withdrawals` 查询。撤回会：

- 把该批合格残差标记停用，此后不再进入拟合；撤过的样本不能用同一编号重新批准备案。
- 停用所有引用过这批样本的估计快照；样本来源不明（无 `sample_codes` 的早期快照）的估计一并停用。
- 已创建的拟装申请仍可查原估计，但停用估计不能再开新单（`POST /rails/{code}/intakes` 返回 409）。
- 为受影响导轨自动排一次重算；干净样本不足 15 条时记为 `waiting_samples`，补录后自动续算。撤回或补录重试只刷新指纹，不重复排队重算。
- 计算与撤回共用同一事务锁：撤回先生效时，随后出结果的估计只使用剩余干净样本。

比较三维孔距、偏置和深度残差，用样本协方差加对角正则化求 Mahalanobis 平方距离，硬约束为距离不超 12 且负载充足。结果附协方差、中心、候选残差和训练摘要。新旧 `classic` 和 `revised` 在 `assets.py` 和库存迁移定义。混代要求实体试装、适配片编号。所有交割需独立实际陪检与负载落在可接受区间。

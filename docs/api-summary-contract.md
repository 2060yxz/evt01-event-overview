# 首页汇总接口契约（OpenAPI 片段 + 字段口径）

`GET /api/events/{event_id}/summary` 是单场首页唯一的汇总口；每个数字单点可下钻：
`GET /api/events/{event_id}/summary/{key}`。

```yaml
openapi: 3.0.3
info:
  title: EVT-01 单场首页汇总
  version: 1.1.0
paths:
  /api/events/{event_id}/summary:
    get:
      summary: 单场首页汇总（全部区块，按我方角色排先后）
      parameters:
        - {name: event_id, in: path, required: true, schema: {type: string, format: uuid}}
      responses:
        '200':
          description: 汇总
          content:
            application/json:
              schema: {$ref: '#/components/schemas/Summary'}
        '404': {description: 活动不存在}
  /api/events/{event_id}/blockers:
    get:
      summary: 阻塞事项（阻塞任务 + 各模块上报）；归档遗留另在 archive_leftovers
      parameters:
        - {name: event_id, in: path, required: true, schema: {type: string, format: uuid}}
      responses:
        '200':
          description: 两条口径分开返回
          content:
            application/json:
              schema:
                type: object
                required: [count, items, scope, archive_leftovers]
                properties:
                  count: {type: integer}
                  scope: {type: string, example: blocked_tasks_and_module_blockers}
                  items:
                    type: array
                    items: {$ref: '#/components/schemas/Blocker'}
                  archive_leftovers:
                    type: object
                    properties:
                      count: {type: integer}
                      items:
                        type: array
                        items: {type: object}
  /api/events/{event_id}/summary/{key}:
    get:
      summary: 单个数字的组成明细（含逐条 items）
      parameters:
        - {name: event_id, in: path, required: true, schema: {type: string, format: uuid}}
        - {name: key, in: path, required: true, schema: {type: string}}
      responses:
        '200':
          description: 明细
          content:
            application/json:
              schema: {$ref: '#/components/schemas/BlockDetail'}
        '404': {description: 该区块数值不可点开或活动不存在}
components:
  schemas:
    Block:
      type: object
      required: [key, name, value, breakdown, connected, link]
      properties:
        key: {type: string, enum: [external_organizer, receivable, resources_negotiated,
                                  registered_count, day_schedule, staff_gap, deliverable,
                                  equity_pending, overdue_total]}
        name: {type: string}
        value: {type: integer, nullable: true, description: 整数；receivable 单位是分}
        breakdown:
          type: array
          items:
            type: object
            properties:
              label: {type: string}
              name: {type: string, deprecated: true, description: 早期字段，等价 label}
              value: {type: integer}
        connected: {type: boolean, description: false = 该模块未接入（桩数据）}
        link: {type: string, description: 下钻地址}
    Summary:
      type: object
      required: [event_id, our_role, role_order, blocks, blockers, updated_at_max]
      properties:
        event_id: {type: string, format: uuid}
        our_role: {type: string, enum: [主办, 协办]}
        role_order:
          type: array
          items: {type: string}
          description: 区块顺序；角色只决定顺序，不增删区块
        blocks:
          type: array
          items: {$ref: '#/components/schemas/Block'}
        cooperation:
          type: array
          items: {type: object}
        blockers:
          type: array
          description: 阻塞事项 = 状态为 blocked 的任务 + 各模块上报的阻塞项
          items: {$ref: '#/components/schemas/Blocker'}
        blockers_scope: {type: string}
        overdue:
          type: object
          properties:
            total: {type: integer}
            task_overdue: {type: integer}
            module_overdue: {type: integer}
        next_step: {type: string, nullable: true}
        updated_at_max: {type: string, format: date-time}
    BlockDetail:
      allOf:
        - $ref: '#/components/schemas/Block'
        - type: object
          properties:
            items:
              type: array
              description: 逐条组成（任务逐条 / 模块逐条）
            sum_of_breakdown: {type: integer}
    Blocker:
      type: object
      required: [source, title]
      properties:
        source: {type: string, enum: [task, module]}
        task_id: {type: string, format: uuid}
        blocker_id: {type: string, format: uuid}
        module: {type: string}
        title: {type: string}
        status: {type: string}
        due_at: {type: string, format: date-time, nullable: true}
        owner_id: {type: string, nullable: true}
        ref_id: {type: string, nullable: true}
        detail: {type: string, nullable: true}
        reported_at: {type: string, format: date-time}
```

## 口径（与上面对应，不含解释性废话）

1. 区块键固定 9 个；`role_order` 只把本角色优先组提到最前，9 个键在任何角色下都返回。
   `我方待收`（`receivable`）与`我方待交付`（`deliverable`）在主办、协办两种视图里都可点开。
2. `value` 与 `sum_of_breakdown` 必须相等；不等就是模块上报与明细不一致，页面显示"不一致"。
3. 金额一律整数分（`receivable`），前端除以 100 显示元；不四舍五入到元。
4. `connected=false` 表示该模块未接入（桩数据），页面显示"未接入"而不是显示 0 冒充真实值。
5. 「阻塞事项」= `status=blocked` 的任务 + `module_blocker` 里未关闭的上报项（`source` 区分）。
   归档闸门另用"未完成任务"口径，见 `GET /api/events/{id}/blockers` 的 `archive_leftovers`。
6. `updated_at_max` 取各模块统计与模块上报阻塞项里最新的一条，不取活动行的时间。

## 复跑（期望值写死，本仓库实测见 docs/rew-curl-raw.txt §5–§6）

```bash
EID=$(curl -s http://127.0.0.1:8099/api/events | python3 -c "import sys,json;print(json.load(sys.stdin)['items'][0]['id'])")
curl -s "http://127.0.0.1:8099/api/events/$EID/summary" \
 | python3 -c "import sys,json;s=json.load(sys.stdin);print([b['key'] for b in s['blocks']])"
# 期望：9 个键全在，前 4 个是主办优先组（registered_count/day_schedule/staff_gap/deliverable）
for k in receivable deliverable equity_pending overdue_total; do
  curl -s "http://127.0.0.1:8099/api/events/$EID/summary/$k" \
   | python3 -c "import sys,json;d=json.load(sys.stdin);assert d['value']==d['sum_of_breakdown'],d;print('$k ok')"
done
# 期望：4 行 ok，无 AssertionError
```

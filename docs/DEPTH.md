# 规则和回归索引

## 功能模块

| 模块 | 使用者动作 | 入口 | 核心文件 | 回归测试 |
|---|---|---|---|---|
| M1 placename_normalizer | 组合词条按业务域和有效期解析，再沿别名展开。 | `placename_normalizer.service` | `src/gazetteamend/placename_normalizer/rewrite.py` `src/gazetteamend/placename_normalizer/contracts.py` | `tests/test_placename_normalizer.py` |
| M2 map_cards | 维护倒排索引，并把业务域的独立召回与词语召回做秩融合。 | `map_cards.service` | `src/gazetteamend/map_cards/retrieval.py` `src/gazetteamend/map_cards/contracts.py` | `tests/test_map_cards.py` |
| M3 district_boundaries | 用行政区沿革别名校验图页地理范围 | `district_boundaries.service` | `src/gazetteamend/district_boundaries/decisions.py` `src/gazetteamend/district_boundaries/contracts.py` | `tests/test_district_boundaries.py` |
| M4 folio_lineage | 同一图号只保留查询时已勘误的新版 | `folio_lineage.service` | `src/gazetteamend/folio_lineage/decisions.py` `src/gazetteamend/folio_lineage/contracts.py` | `tests/test_folio_lineage.py` |
| M5 publication_window | 发布和下架的年款查询窗口相交 | `publication_window.service` | `src/gazetteamend/publication_window/decisions.py` `src/gazetteamend/publication_window/contracts.py` | `tests/test_publication_window.py` |
| M6 retraction_registry | 屏蔽撤回的重制图签以及版本组 | `retraction_registry.service` | `src/gazetteamend/retraction_registry/decisions.py` `src/gazetteamend/retraction_registry/contracts.py` | `tests/test_retraction_registry.py` |
| M7 map_locator | 按交付门槛生成业务动作，附参考数据和诊断。 | `map_locator.service` | `src/gazetteamend/map_locator/publication.py` `src/gazetteamend/map_locator/contracts.py` | `tests/test_map_locator.py` |

## 边界回归

| 编号 | 业务边界 | 处理位置 | 测试 |
|---|---|---|---|
| TRAP-54 | 更新词条后下一次检索使用新展开。 | `src/gazetteamend/placename_normalizer/rewrite.py` | `tests/test_placename_normalizer.py::TestBusinessRules::test_replacement_drops_previous_expansion` |
| TRAP-50 | 两个召回通道用名次合并，重复候选未重复占位。 | `src/gazetteamend/map_cards/retrieval.py` | `tests/test_map_cards.py::TestBusinessRules::test_reciprocal_ranking` |
| TRAP-42 | 未来版本及撤回记录被排除。 | `src/gazetteamend/map_cards/retrieval.py` | `tests/test_map_cards.py::TestBusinessRules::test_visibility_clock` |
| TRAP-43 | 没有可交付候选时给出空动作和原因。 | `src/gazetteamend/map_locator/publication.py` | `tests/test_map_locator.py::TestBusinessRules::test_empty_decision` |
| TRAP-53 | 同条业务记录重放时其他写请求不会改写结果；重排在预期版本中确定。 | `src/gazetteamend/desk.py` | `tests/test_release_lifecycle.py::TestReleaseLifecycle::test_request_does_not_inherit_previous_candidates` |
| TRAP-26 | 两个调用方不能用同一旧版本各自推进发布。 | `src/gazetteamend/desk.py` | `tests/test_release_lifecycle.py::TestReleaseLifecycle::test_stale_revision_does_not_publish` |
| TRAP-14 | 同一批内重复业务键被一并隔离。 | `src/gazetteamend/placename_normalizer/service.py` | `tests/test_placename_normalizer.py::TestBusinessRules::test_reject_duplicate_references` |
| TRAP-23 | 档期结束端点不能排入新任务。 | `src/gazetteamend/publication_window/decisions.py` | `tests/test_publication_window.py::TestBusinessRules::test_exclusive_end` |
| TRAP-60 | 请求的行政区线索独立召回，被印证的冷门图页排在仅同名的热门图页之前。 | `src/gazetteamend/map_cards/retrieval.py` | `tests/test_attribution_rules.py::IndependentClueLaneTests` |
| TRAP-61 | 改名旧地经词条展开后仍能召回，作用域之外不展开。 | `src/gazetteamend/placename_normalizer/rewrite.py` | `tests/test_attribution_rules.py::DeskEndToEndTests::test_renamed_place_is_found_through_glossary_expansion` |
| TRAP-62 | 撤回图签及其版本组在所有通道消失，其认定的归属同步失效；到期后解除。 | `src/gazetteamend/retraction_registry/decisions.py` | `tests/test_attribution_rules.py::RetractionInvalidationTests` |
| TRAP-63 | 同名候选指向多处且线索无法区分时返回待核、暂停发布；独立线索可解歧。 | `src/gazetteamend/map_locator/publication.py` | `tests/test_attribution_rules.py::PendingReviewGateTests` |
| TRAP-64 | 归属未确认前不输出在架链接，行政区门槛淘汰归属不符的图页。 | `src/gazetteamend/district_boundaries/decisions.py` | `tests/test_attribution_rules.py::DeskEndToEndTests::test_jurisdiction_clue_delivers_only_the_confirmed_place` |

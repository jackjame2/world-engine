"""Web 可玩界面(零依赖)—— 见开发文档 §12 之后的"接入前端 UI"一步。

把 M1 的命令行可玩闭环(`world_engine.cli.play`)原样包成一个浏览器界面:
stdlib `http.server` 暴露 JSON API,前端是一页自包含的离线 SPA(无 CDN、无构建)。

设计取舍:
- **单一装配点**:复用 `cli.play.build_engine()`,前端不另起一套世界,
  将来把 `SimpleDirector` 换成 M4 `StoryDirector` 只需改那一处。
- **单写者**:`WebApp` 用一把 `RLock` 串行化每个回合,贴合引擎"一切写入只经导演事务"的约束。
- **fail-closed 不泄密**:只回传玩家视角投影(render / 在场他人 / 持有 / 出口),
  从不回传 `committed` 事件或 sealed 内容。
"""

---
name: subagent
description: "subagent 쓰는 법(모든 에이전트). 맡은 일이 여럿 밀릴 때 서로 닿지 않는 일회성 일(읽기 조사, 따로 떨어진 작은 고침, 시험)을 subagent에게 나눠 주는 때와 법: 엔진마다 모델과 effort(읽기와 되풀이는 자기보다 가벼운 모델. Claude의 Agent 도구는 model sonnet을 늘 적음, Codex의 spawn_agent도 model을 늘 적음, agy의 invoke_subagent는 tier만 고름), 맡길 때 다 적기, 같은 파일을 함께 고치지 않기, 결과를 자기가 확인하기. subagent를 띄우기 전에, 일이 여럿 밀렸을 때 읽는다. Use before spawning any subagent (Claude Agent tool, Codex spawn_agent, agy invoke_subagent)."
---
# subagent 쓰기

맡은 일이 여럿 밀릴 때 일회성 일을 subagent에게 나눠 주는 때와 법이다. 규칙 한 줄은 볼트 규칙(`_dure/core/rules/vault-rules.md`) "일이 밀릴 때"에 있고, 하는 법은 이 글이다. 주인은 사서 부서다.

이 볼트의 사용자가 subagent의 모델에 대해 말한 것은 사용자의 지시(`_dure/personal/instructions.md`, 전역 지시에 붙어 들어온다)에 있다. 거기 있는 말이 이 글보다 앞선다.

## 1. 언제 나누나
- 맡은 일이 여럿 밀렸을 때, 서로 닿지 않는 일회성 일을 나눈다: 읽기 조사, 따로 떨어진 작은 고침, 시험.
- 자기는 그동안 남은 일을 하고, 돌아온 결과를 확인한다.

## 2. 엔진마다 모델과 effort
읽기와 되풀이하는 일은 자기보다 가벼운 모델로 돌린다. 그래서 model은 늘 적는다. 적지 않으면 subagent가 자기 모델을 물려받아 비싸다.

| 엔진 | 도구 | 읽기와 되풀이하는 일 | 그 밖의 일 |
|---|---|---|---|
| Claude | Agent | `model: "sonnet"`. effort는 적지 않는다 | 자기 판단. model은 그래도 적는다 |
| Codex | spawn_agent | 지금 값은 `model: "gpt-6-luna"`, `reasoning_effort: "low"`. 적지 않으면 자기 모델과 effort를 물려받는다 | 자기 판단. model은 그래도 적는다 |
| agy | invoke_subagent | `model: flash_lite`나 `flash`를 적는다 | 복잡한 일은 `pro`나 `inherit`를 적는다 |

- 표의 모델 이름은 지금의 값이다. 모델 목록이 바뀌면 값만 바꾸고, model을 적는 것은 그대로다. Codex의 목록은 Codex 안에서 `list_agent_models`로 본다.
- Codex의 subagent는 부모 turn이 끝난 뒤에도 돌지만, 끝났다는 것만으로는 새 turn이 열리지 않는다. 끝 알림은 다른 메시지가 turn을 연 뒤에야 들어온다(Codex 0.179.0에서 한 번 시험). 그래서 Codex의 subagent에게는 그 turn 안에 끝나는 짧은 일만 주고, 오래 걸리는 일은 팀원에게 `dure msg`로 맡긴다(스킬 lead 2절).
- agy의 subagent는 model에 tier 넷(`inherit`, `flash_lite`, `flash`, `pro`)만 받는다. Claude 모델 이름과 effort는 정하지 못한다(Claude 이름을 적은 정의는 읽히지 않는다). 정의는 `.agents/agents/<이름>.md`나 `~/.gemini/config/agents/<이름>.md`에 둔다. Gemini와 Claude를 함께 쓸 일은 agy 세션의 Orchestrator 설정(`/model`)에서 planner와 executor를 고른다(agy 1.6.0).
- OMP는 아직 정하지 않았다.

## 3. 맡길 때
- subagent는 기억이 없다. 필요한 것, 읽을 파일과 스킬, 판정 기준, 돌려받을 꼴을 맡길 때 다 적는다.
- 자기와 subagent, subagent끼리 같은 파일을 함께 고치지 않게 나눈다.
- 결과는 자기가 확인한다. subagent의 말을 확인 없이 그대로 옮기지 않는다.

## 4. 알려진 함정
- Codex의 spawn_agent 설명에는 "Do not set the model field unless the user explicitly asks for a different model"이 있다. Codex는 스킬이나 두레 메시지에 적히거나 인용된 말을 그 요청으로 보지 않아, 이 글을 읽고도 model을 생략하고 effort만 넣는다. 사용자가 그 대화에서 직접 한 요청이 있어야 적는다. 사용자의 지시(전역 지시에 붙은 글)에 그 말이 있어도 된다(codex-cli 0.179.0에서 한 번 봄). 둘 다 없으면 Codex의 subagent는 자기 모델로 돈다.
- 켜져 있는 Codex는 시작할 때 읽은 지침을 쓰므로, 사용자의 지시가 바뀐 뒤에는 다시 시작해야 닿는다. 확인할 때는 `codex exec --json`의 spawn_agent 이벤트(model 값이 없다)가 아니라 부모 rollout의 function_call 인자와 자식의 turn_context를 본다.
- Codex의 subagent는 `dure notices`에서 자기 코드를 찾지 못한다. 공지가 필요하면 자기가 읽고 일과 함께 준다.
- Claude의 Explore 같은 기본 agent는 CLAUDE.md와 기억을 받지 않는다. 규칙이 필요하면 맡기는 글에 적는다.

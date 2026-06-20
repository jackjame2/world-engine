"""生成:意图→声明、投影上下文产出、保守抽取、重写(开发文档 §9)。"""
import pytest

from world_engine.canon.memory_canon import MemoryCanon
from world_engine.epistemics.store import InMemoryEpistemics
from world_engine.generation.extract import claims_from_intent, extract_claims
from world_engine.generation.produce import build_npc_prompt, produce
from world_engine.generation.revise import revise
from world_engine.llm.stub import StubProvider
from world_engine.schemas.entities import Character, Location, Persona
from world_engine.schemas.events import Event, EventKind
from world_engine.schemas.generation import ClaimType, ProposedNarration, Violation

LOC = "loc_a"
PLAYER, NPC, SECRET = "char_player", "char_npc", "char_secret_traitor"


def _ch(cid, name, *, sealed=False):
    return Character(id=cid, name=name, persona=Persona(summary="一个角色", traits=["谨慎"], speech_style="平实"),
                     location_id=LOC, sealed=sealed)


@pytest.fixture
def epi():
    events = [
        Event(turn=0, kind=EventKind.SPAWN_LOCATION, payload=Location(id=LOC, name="村口").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(PLAYER, "旅人").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(NPC, "铁匠老吴").model_dump()),
        Event(turn=0, kind=EventKind.SPAWN_CHARACTER, payload=_ch(SECRET, "暗桩", sealed=True).model_dump()),
    ]
    return InMemoryEpistemics(MemoryCanon.from_events(events))


# ---- 意图 → 声明(确定性主路径)------------------------------------------

def test_claims_from_intent_covers_kinds():
    events = [
        Event(turn=1, kind=EventKind.MOVE, actor_id=PLAYER, payload={"to": "loc_b"}),
        Event(turn=1, kind=EventKind.GIVE, actor_id=PLAYER, payload={"item": "item_x", "to": NPC}),
        Event(turn=1, kind=EventKind.KILL, actor_id=PLAYER, payload={"target": NPC}),
        Event(turn=1, kind=EventKind.SPEAK, actor_id=PLAYER, payload={"text": "你好"}),
    ]
    claims = claims_from_intent(events)
    preds = {(c.type, c.proposition.predicate) for c in claims}
    assert (ClaimType.STATE_CHANGE, "location") in preds
    assert (ClaimType.STATE_CHANGE, "holds") in preds
    assert (ClaimType.STATE_CHANGE, "status") in preds
    assert (ClaimType.DIALOGUE, "status") in preds


# ---- 产出:上下文 = 投影,sealed 永不入提示词 -----------------------------

def test_npc_prompt_excludes_sealed_content(epi):
    view = epi.project(NPC)
    prompt = build_npc_prompt(epi._canon.character(NPC), view, player_speech="你好")
    assert "铁匠老吴" in prompt          # 自己
    assert "旅人" in prompt              # 同场可见
    assert "暗桩" not in prompt          # sealed 角色绝不出现在提示词里(防泄密 by construction)


def test_produce_returns_narration(epi):
    view = epi.project(NPC)
    proposal = produce(epi._canon.character(NPC), view, "你好", StubProvider())
    assert isinstance(proposal, ProposedNarration)
    assert proposal.actor_id == NPC
    assert proposal.text  # Stub 返回固定文本


# ---- 保守抽取:只接纳能落到已知 id 的命题 ---------------------------------

class _FakeExtractProvider:
    def __init__(self, dicts): self._dicts = dicts
    def narrate(self, prompt): return ""
    def extract(self, text, schema): return self._dicts
    def judge(self, q, g): return True


def test_extract_claims_keeps_known_ids_only(epi):
    provider = _FakeExtractProvider([
        {"subject": NPC, "predicate": "status", "object": "alive"},   # 已知 id → 保留
        {"subject": "铁匠", "predicate": "status", "object": "alive"}, # 称呼非 id → 丢弃
    ])
    claims = extract_claims("……", actor_id=NPC, provider=provider, canon=epi._canon)
    assert len(claims) == 1
    assert claims[0].proposition.subject == NPC


def test_extract_claims_swallows_provider_error(epi):
    class _Boom:
        def extract(self, *a, **k): raise RuntimeError("boom")
    assert extract_claims("x", NPC, _Boom(), epi._canon) == []


# ---- 重写 -----------------------------------------------------------------

def test_revise_returns_new_narration(epi):
    view = epi.project(NPC)
    prev = ProposedNarration(actor_id=NPC, text="旧台词")
    out = revise(epi._canon.character(NPC), view, "你好", prev,
                 [Violation(rule="epistemic_leak", severity="hard", reason="越界")], StubProvider())
    assert isinstance(out, ProposedNarration) and out.actor_id == NPC

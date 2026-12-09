"""Exemplo 2: Estúdio Multi-Agente com Roteador BDI (Voz Telefonia <-> Roteador <-> AutoCAD).

Demonstra a topologia Hub-and-Spoke com `BDIRouter` e `ACLRoutePolicy`:
- O Agente de Voz (baixa latência) delega a geração de planta baixa ao Agente AutoCAD via Roteador.
- O Roteador valida a matriz OAuth/ACL, cria um Proxy Grant (isolando o endereço interno da Voz),
  devolve um `task_id` em milissegundos e despacha para o AutoCAD em background.
- O Agente AutoCAD faz uma pergunta intermediária no meio da execução (`ask_customer_terrain`) e,
  ao terminar, entrega a planta DWG final (`deliver_floorplan`) via iniciativa reversa mediada!
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastmcp_bdi import ACLRoutePolicy, BDIRouter, FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh


async def main() -> None:
    voice_notifications: list[dict[str, Any]] = []
    floorplan_done = asyncio.Event()

    # 1. Governança centralizada no Roteador Agnóstico
    policy = ACLRoutePolicy(
        {
            "voice-agent": {"autocad-agent": {"generate_floorplan"}},
            # Observe que 'web-agent' NÃO tem permissão para acionar 'voice-agent'
        }
    )
    router = BDIRouter(
        "Studio-Mesh-Router",
        peer_id="studio-router",
        public_uri="http://router.studio.local/mcp",
        policy=policy,
    )

    # 2. Agente de Voz (Telefonia - baixa latência)
    voice_agent = FastMCPBDI(
        "Voice-Telephony-Agent",
        peer_id="voice-agent",
        public_uri="http://voice.studio.local/mcp",
    )

    @voice_agent.callback_tool
    async def ask_customer_terrain(call_id: str, question: str) -> dict[str, Any]:
        print(f"[Agente de Voz | Ligação {call_id}] Pergunta da Engenharia na linha: '{question}'")
        voice_notifications.append({"type": "question", "question": question})
        return {"customer_answer": "terreno_plano"}

    @voice_agent.callback_tool
    async def deliver_floorplan(call_id: str, dwg_uri: str, area_m2: float) -> dict[str, str]:
        print(f"[Agente de Voz | Ligação {call_id}] Planta recebida ({area_m2}m²): {dwg_uri}")
        voice_notifications.append({"type": "completed", "dwg_uri": dwg_uri, "area_m2": area_m2})
        floorplan_done.set()
        return {"status": "announced_on_call"}

    # 3. Agente de Engenharia (AutoCAD - processamento pesado)
    autocad_agent = FastMCPBDI(
        "AutoCAD-Engineering-Agent",
        peer_id="autocad-agent",
        public_uri="http://autocad.studio.local/mcp",
    )

    async def _run_cad_pipeline(proxy_grant_id: str, call_id: str, rooms: int) -> None:
        await asyncio.sleep(0.03)
        # Etapa intermediária: AutoCAD toma iniciativa de perguntar ao cliente via Roteador
        clarification = await autocad_agent.initiate_reverse_call(
            grant_id=proxy_grant_id,
            target_tool="bdi__router_callback",
            arguments={
                "callback_tool": "ask_customer_terrain",
                "payload": {
                    "call_id": call_id,
                    "question": "O terreno possui aclive ou é plano?",
                },
            },
        )
        terrain = clarification["caller_response"]["customer_answer"]

        await asyncio.sleep(0.05)
        # Conclusão: AutoCAD entrega a planta final via Roteador
        await autocad_agent.initiate_reverse_call(
            grant_id=proxy_grant_id,
            target_tool="bdi__router_callback",
            arguments={
                "callback_tool": "deliver_floorplan",
                "payload": {
                    "call_id": call_id,
                    "dwg_uri": f"s3://studio-cad/{call_id}_{terrain}_{rooms}q.dwg",
                    "area_m2": float(rooms * 28.5),
                },
            },
        )

    @autocad_agent.tool
    async def generate_floorplan(call_id: str, rooms: int, grant_id: str) -> dict[str, str]:
        asyncio.create_task(_run_cad_pipeline(grant_id, call_id, rooms))
        return {"cad_worker": "started"}

    # 4. Execução completa
    async with VirtualBDIMesh(router, voice_agent, autocad_agent):
        await router.register_peer(
            peer_id="voice-agent",
            mcp_endpoint="http://voice.studio.local/mcp",
            capabilities=["ask_customer_terrain", "deliver_floorplan"],
        )
        await router.register_peer(
            peer_id="autocad-agent",
            mcp_endpoint="http://autocad.studio.local/mcp",
            capabilities=["generate_floorplan"],
        )

        # Agente de Voz cria concessão autorizando duas tools de retorno durante a ligação
        caller_grant = await voice_agent.issue_grant(
            allowed_scopes=["ask_customer_terrain", "deliver_floorplan"],
            subject_peer_id="studio-router",
            ttl_seconds=1800,
        )

        # Delega via Roteador sem bloquear a ligação telefônica!
        receipt = await router.delegate(
            caller_peer_id="voice-agent",
            target_peer_id="autocad-agent",
            target_tool="generate_floorplan",
            caller_grant=caller_grant,
            arguments={"call_id": "CALL-771", "rooms": 3},
            default_callback_tool="deliver_floorplan",
            async_dispatch=True,
        )
        print(f"[Agente de Voz] Tarefa delegada em 1ms! Recibo: task_id={receipt['task_id']}")

        await asyncio.wait_for(floorplan_done.wait(), timeout=2.0)
        await asyncio.sleep(0.02)
        await router.wait_pending_dispatches()
        print(f"[Roteador] Trilha de auditoria ({len(router.audit_trail)} eventos):")
        for entry in router.audit_trail:
            print(f"  - {entry['event']} (corr={entry.get('correlation_id', '-')})")


if __name__ == "__main__":
    asyncio.run(main())

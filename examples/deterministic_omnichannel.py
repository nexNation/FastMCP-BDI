"""Exemplo 1: Comunicação 100% Determinística (Sem IA) — Omnichannel Chat <-> Billing Worker.

Demonstra como um sistema tradicional de Chat Omnichannel aciona um worker pesado de faturamento
entregando no consumo o contrato de retorno (`InitiativeGrant` com `expected_output_schema`,
`single_use=True` e escopo estrito `["on_invoice_ready"]`).

Quando o worker conclui o processamento em background, ele assume a iniciativa, abre uma nova
sessão MCP autenticada contra o Omnichannel (cujo middleware oculta ferramentas internas como
`transfer_human_queue`) e entrega o boleto validado por contrato.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

from fastmcp_bdi import FastMCPBDI
from fastmcp_bdi.testing import VirtualBDIMesh


async def main() -> None:
    inbox_events: list[dict[str, Any]] = []
    job_completed_event = asyncio.Event()

    # 1. Nó A: Gateway Determinístico de Chat Omnichannel (zero LLM)
    omnichannel = FastMCPBDI(
        "Omnichannel-Gateway",
        peer_id="omnichannel-core",
        public_uri="http://omnichannel.local/mcp",
    )

    @omnichannel.tool
    async def transfer_human_queue(ticket_id: str, queue: str) -> dict[str, str]:
        """Ferramenta interna do Omnichannel — NÃO deve ficar visível ao Billing Worker!"""
        return {"ticket_id": ticket_id, "transferred_to": queue}

    @omnichannel.callback_tool
    async def on_invoice_ready(
        ticket_id: str,
        invoice_url: str,
        amount_brl: float,
    ) -> dict[str, str]:
        """Callback autorizado para retorno assíncrono de faturamento."""
        inbox_events.append(
            {
                "ticket_id": ticket_id,
                "invoice_url": invoice_url,
                "amount_brl": amount_brl,
            }
        )
        job_completed_event.set()
        return {"delivery_status": "sent_to_whatsapp_customer"}

    # 2. Nó B: Worker Determinístico de Faturamento em Lote
    billing_worker = FastMCPBDI(
        "Billing-Batch-Worker",
        peer_id="billing-worker-01",
        public_uri="http://billing.local/mcp",
    )

    async def _heavy_pdf_generation(grant_id: str, ticket_id: str, amount_brl: float) -> None:
        await asyncio.sleep(0.05)  # Simula geração pesada de PDF/registro bancário
        # Inversão de Iniciativa: o Billing Worker acorda e chama o Omnichannel de volta!
        result = await billing_worker.initiate_reverse_call(
            grant_id=grant_id,
            target_tool="on_invoice_ready",
            arguments={
                "ticket_id": ticket_id,
                "invoice_url": f"https://cdn.billing.local/boletos/{ticket_id}.pdf",
                "amount_brl": amount_brl,
            },
        )
        print(f"[Billing Worker] Retorno reverso entregue com sucesso: {result}")

    @billing_worker.tool
    async def enqueue_invoice_job(
        ticket_id: str,
        amount_brl: float,
        grant: dict[str, Any],
    ) -> dict[str, str]:
        registered = await billing_worker.register_inbound_grant(grant)
        asyncio.create_task(_heavy_pdf_generation(registered.grant_id, ticket_id, amount_brl))
        return {"job_status": "queued", "grant_id": registered.grant_id}

    # 3. Execução na malha Streamable HTTP
    async with VirtualBDIMesh(omnichannel, billing_worker) as mesh:
        # Omnichannel emite concessão reversa de uso único com contrato JSON Schema estrito
        return_contract_schema = {
            "type": "object",
            "required": ["ticket_id", "invoice_url", "amount_brl"],
            "properties": {
                "ticket_id": {"type": "string"},
                "invoice_url": {"type": "string", "pattern": "^https://"},
                "amount_brl": {"type": "number", "minimum": 0.01},
            },
            "additionalProperties": False,
        }
        grant = await omnichannel.issue_grant(
            allowed_scopes=["on_invoice_ready"],
            subject_peer_id="billing-worker-01",
            ttl_seconds=300,
            single_use=True,
            expected_output_schema=return_contract_schema,
        )

        # Omnichannel dispara o job e encerra a sessão imediatamente
        worker_transport = StreamableHttpTransport(
            "http://billing.local/mcp",
            httpx_client_factory=mesh.client_factory,
        )
        async with Client(worker_transport) as client:
            ack = await client.call_tool(
                "enqueue_invoice_job",
                {
                    "ticket_id": "TKT-9042",
                    "amount_brl": 1490.50,
                    "grant": grant.model_dump(mode="json"),
                },
            )
            print(f"[Omnichannel] ACK imediato recebido (conexão livre): {ack.data}")

        # Aguarda o Billing Worker assumir a iniciativa reversa
        await asyncio.wait_for(job_completed_event.wait(), timeout=2.0)
        await asyncio.sleep(0.02)  # Permite encerramento limpo da sessão HTTP reversa do worker
        print(f"[Omnichannel] Evento recebido do worker: {inbox_events[0]}")


if __name__ == "__main__":
    asyncio.run(main())

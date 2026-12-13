# BioFinOps | Auditoría FinOps y Diagnóstico para Nextflow en AWS

> **Track:** Productividad laboral · **Hackathon AWS desde Cero (Código Facilito)**  
> **Demo en vivo:** [https://d3cwjn55r0bi3g.cloudfront.net](https://d3cwjn55r0bi3g.cloudfront.net)

**BioFinOps** es una plataforma serverless en AWS que analiza archivos de ejecución reales de pipelines bioinformáticos **Nextflow** (`trace.txt`, `nextflow.config` y `.nextflow.log`) para:

1. **Detectar sobreaprovisionamiento de RAM y CPU** (desperdicio típico del 50–80% en genómica en la nube).
2. **Calcular el ahorro real en AWS** combinando *right-sizing*, **EC2 Spot** y **AWS Graviton (ARM64)**.
3. **Diagnosticar fallos críticos** como `exit 137 (OOM)` y `exit 140 (timeout)`.
4. **Generar un `nextflow.config` optimizado y seguro** (con margen de seguridad configurable y `errorStrategy = 'retry'`), asistido por **Amazon Bedrock (`us.amazon.nova-lite-v1:0`)** vía `Converse API` y **caché determinista por hash SHA-256** en DynamoDB.

---

## Vista previa de la Demo

![Dashboard BioFinOps analizando nf-core/sarek](docs/images/biofinops-dashboard.png)

---

## Casos de Uso en la Demo
- **`nf-core/sarek` (Genómica clínica):** Detecta **2 fallos críticos OOM (`exit 137`)** en `BWAMEM1_MEM` y `GATK4_HAPLOTYPECALLER` (subiendo de 16 GB a 28 GB) mientras reduce el costo mensual en **~74.8%** al ajustar los demás procesos.
- **`nf-core/rnaseq` (Transcriptómica):** Identifica sobreaprovisionamiento masivo de RAM/CPU en `STAR_ALIGN`, `SALMON_QUANT` y `TRIMGALORE`, proyectando un ahorro del **~79.6%** con *right-sizing* + Spot + Graviton.
- **`nf-core/mag` (Metagenómica):** Optimiza cargas heterogéneas de ensamblado y binning (`MEGAHIT`, `GTDBTK`) combinando instancias ARM64 (`m7g`/`c7g`) y EC2 Spot (**~79%** de ahorro).

---

## Arquitectura Serverless en AWS

```mermaid
flowchart LR
    User["Investigador / Bioinformático"] --> CF["Amazon CloudFront (HTTPS + OAC)"]
    CF --> S3Web["Amazon S3 (Frontend React + Vite)"]
    User --> APIGW["Amazon API Gateway (HTTP API)"]
    APIGW --> Lambda["AWS Lambda (Python 3.12 ARM64)"]
    Lambda --> Engine["Motor FinOps Determinista"]
    Lambda --> DDB["Amazon DynamoDB (Caché SHA-256 + Historial)"]
    Lambda --> S3Data["Amazon S3 (Trazas + Reportes JSON + Configs)"]
    Lambda --> Bedrock["Amazon Bedrock (Nova Lite Converse API)"]
```

### Servicios AWS utilizados
- **AWS CDK (TypeScript):** Infraestructura como código reproducible (`infra/`).
- **Amazon CloudFront + S3 (OAC):** Hosting estático seguro sobre HTTPS sin acceso público directo al bucket.
- **Amazon API Gateway (HTTP API) + AWS Lambda (Python 3.12 `arm64`):** API REST serverless (`GET /health`, `GET /samples`, `POST /analyze`, `GET /history`, `GET /history/{id}`).
- **Amazon DynamoDB (On-Demand):** Tabla única para historial de auditorías y caché por `content_hash` (SHA-256) con TTL de 30 días.
- **Amazon S3 (Privado + Lifecycle 30 días):** Almacenamiento de trazas, reportes JSON completos y `nextflow.config` optimizados.
- **Amazon Bedrock (`us.amazon.nova-lite-v1:0`):** Diagnóstico ejecutivo en español con fallback determinista automático ante throttling/cuota `0`, y badge de **Transparencia FinOps** (tokens y costo USD exacto).
- **AWS IAM + CloudWatch Logs + AWS Budgets:** Roles de mínimos privilegios, retención de logs de 7 días y alerta mensual de USD 5.

---

## Roadmap Futuro
- Soporte nativo para trazas de **Snakemake** y **WDL / Cromwell**.
- **GitHub Action FinOps** que audite PRs con cambios en `nextflow.config` antes de lanzar corridas en producción.
- Comparativa multi-región automática en AWS.

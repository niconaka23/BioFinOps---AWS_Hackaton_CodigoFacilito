"""AWS EC2 pricing catalog and instance selector for us-east-2 (Ohio)."""

from __future__ import annotations

from dataclasses import dataclass

AWS_REGION = "us-east-2"


@dataclass(frozen=True)
class EC2InstanceSpec:
    """EC2 instance specification and pricing in us-east-2."""

    instance_type: str
    family: str
    vcpus: int
    memory_gb: float
    arch: str  # "x86_64" or "arm64"
    on_demand_usd_hr: float
    spot_usd_hr: float


# Representative AWS EC2 On-Demand & Spot pricing for us-east-2 (Ohio)
# Includes x86_64 (t3/c6i/m6i/r6i) and AWS Graviton arm64 (c7g/m7g/r7g)
EC2_CATALOG: tuple[EC2InstanceSpec, ...] = (
    # General Purpose x86_64
    EC2InstanceSpec("t3.medium", "t3", 2, 4.0, "x86_64", 0.0416, 0.0135),
    EC2InstanceSpec("m6i.large", "m6i", 2, 8.0, "x86_64", 0.0960, 0.0310),
    EC2InstanceSpec("m6i.xlarge", "m6i", 4, 16.0, "x86_64", 0.1920, 0.0620),
    EC2InstanceSpec("m6i.2xlarge", "m6i", 8, 32.0, "x86_64", 0.3840, 0.1240),
    EC2InstanceSpec("m6i.4xlarge", "m6i", 16, 64.0, "x86_64", 0.7680, 0.2480),
    EC2InstanceSpec("m6i.8xlarge", "m6i", 32, 128.0, "x86_64", 1.5360, 0.4960),
    # Compute Optimized x86_64
    EC2InstanceSpec("c6i.large", "c6i", 2, 4.0, "x86_64", 0.0850, 0.0275),
    EC2InstanceSpec("c6i.xlarge", "c6i", 4, 8.0, "x86_64", 0.1700, 0.0550),
    EC2InstanceSpec("c6i.2xlarge", "c6i", 8, 16.0, "x86_64", 0.3400, 0.1100),
    EC2InstanceSpec("c6i.4xlarge", "c6i", 16, 32.0, "x86_64", 0.6800, 0.2200),
    EC2InstanceSpec("c6i.8xlarge", "c6i", 32, 64.0, "x86_64", 1.3600, 0.4400),
    # Memory Optimized x86_64
    EC2InstanceSpec("r6i.large", "r6i", 2, 16.0, "x86_64", 0.1260, 0.0410),
    EC2InstanceSpec("r6i.xlarge", "r6i", 4, 32.0, "x86_64", 0.2520, 0.0820),
    EC2InstanceSpec("r6i.2xlarge", "r6i", 8, 64.0, "x86_64", 0.5040, 0.1640),
    EC2InstanceSpec("r6i.4xlarge", "r6i", 16, 128.0, "x86_64", 1.0080, 0.3280),
    EC2InstanceSpec("r6i.8xlarge", "r6i", 32, 256.0, "x86_64", 2.0160, 0.6550),
    # General Purpose Graviton (ARM64)
    EC2InstanceSpec("m7g.medium", "m7g", 1, 4.0, "arm64", 0.0408, 0.0125),
    EC2InstanceSpec("m7g.large", "m7g", 2, 8.0, "arm64", 0.0816, 0.0250),
    EC2InstanceSpec("m7g.xlarge", "m7g", 4, 16.0, "arm64", 0.1632, 0.0500),
    EC2InstanceSpec("m7g.2xlarge", "m7g", 8, 32.0, "arm64", 0.3264, 0.1000),
    EC2InstanceSpec("m7g.4xlarge", "m7g", 16, 64.0, "arm64", 0.6528, 0.2000),
    EC2InstanceSpec("m7g.8xlarge", "m7g", 32, 128.0, "arm64", 1.3056, 0.4000),
    # Compute Optimized Graviton (ARM64)
    EC2InstanceSpec("c7g.large", "c7g", 2, 4.0, "arm64", 0.0725, 0.0225),
    EC2InstanceSpec("c7g.xlarge", "c7g", 4, 8.0, "arm64", 0.1450, 0.0450),
    EC2InstanceSpec("c7g.2xlarge", "c7g", 8, 16.0, "arm64", 0.2900, 0.0900),
    EC2InstanceSpec("c7g.4xlarge", "c7g", 16, 32.0, "arm64", 0.5800, 0.1800),
    EC2InstanceSpec("c7g.8xlarge", "c7g", 32, 64.0, "arm64", 1.1600, 0.3600),
    # Memory Optimized Graviton (ARM64)
    EC2InstanceSpec("r7g.large", "r7g", 2, 16.0, "arm64", 0.1071, 0.0330),
    EC2InstanceSpec("r7g.xlarge", "r7g", 4, 32.0, "arm64", 0.2142, 0.0660),
    EC2InstanceSpec("r7g.2xlarge", "r7g", 8, 64.0, "arm64", 0.4284, 0.1320),
    EC2InstanceSpec("r7g.4xlarge", "r7g", 16, 128.0, "arm64", 0.8568, 0.2640),
    EC2InstanceSpec("r7g.8xlarge", "r7g", 32, 256.0, "arm64", 1.7136, 0.5280),
)


def select_best_instance(
    required_vcpus: int,
    required_memory_gb: float,
    arch: str = "x86_64",
    use_spot: bool = False,
) -> EC2InstanceSpec:
    """Select the lowest-cost EC2 instance in us-east-2 meeting vCPU and RAM requirements."""
    vcpus_needed = max(1, int(required_vcpus))
    ram_needed = max(0.5, float(required_memory_gb))

    candidates = [
        inst
        for inst in EC2_CATALOG
        if inst.arch == arch
        and inst.vcpus >= vcpus_needed
        and inst.memory_gb >= ram_needed
    ]

    if not candidates:
        # Fallback to largest available instance of requested architecture
        arch_pool = [inst for inst in EC2_CATALOG if inst.arch == arch] or list(EC2_CATALOG)
        return max(arch_pool, key=lambda i: (i.memory_gb, i.vcpus))

    key_fn = (lambda i: i.spot_usd_hr) if use_spot else (lambda i: i.on_demand_usd_hr)
    return min(candidates, key=key_fn)


def compute_task_cost_usd(
    runtime_sec: float,
    instance: EC2InstanceSpec,
    use_spot: bool = False,
) -> float:
    """Compute USD cost for a single task duration on the given EC2 instance."""
    hours = max(0.0, runtime_sec) / 3600.0
    rate = instance.spot_usd_hr if use_spot else instance.on_demand_usd_hr
    return round(hours * rate, 6)

#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { BioOpsFinOpsStack } from '../lib/bioops-finops-stack';

const app = new cdk.App();

new BioOpsFinOpsStack(app, 'BioOpsFinOpsStack', {
  env: {
    account: process.env.CDK_DEFAULT_ACCOUNT,
    region: process.env.CDK_DEFAULT_REGION || 'us-east-2',
  },
  description:
    'BioOps FinOps serverless platform (S3, CloudFront OAC, DynamoDB, Lambda ARM64, HTTP API, Bedrock Nova Lite)',
});

import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import { HttpLambdaIntegration } from 'aws-cdk-lib/aws-apigatewayv2-integrations';
import * as cloudfront from 'aws-cdk-lib/aws-cloudfront';
import * as origins from 'aws-cdk-lib/aws-cloudfront-origins';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';

export class BioOpsFinOpsStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // 1. Private S3 bucket for traces, optimized configs, and JSON audit reports
    const dataBucket = new s3.Bucket(this, 'DataBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
      lifecycleRules: [
        {
          id: 'ExpireOldAnalysesAfter30Days',
          expiration: cdk.Duration.days(30),
        },
      ],
    });

    // 2. Private S3 bucket for the static React + Vite frontend
    const frontendBucket = new s3.Bucket(this, 'FrontendBucket', {
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // 3. CloudFront Distribution with Origin Access Control (OAC) over HTTPS
    const frontendDistribution = new cloudfront.Distribution(
      this,
      'FrontendDistribution',
      {
        comment: 'BioOps FinOps Web Dashboard CDN',
        defaultRootObject: 'index.html',
        priceClass: cloudfront.PriceClass.PRICE_CLASS_100,
        defaultBehavior: {
          origin: origins.S3BucketOrigin.withOriginAccessControl(frontendBucket),
          viewerProtocolPolicy:
            cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
          cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
        },
        errorResponses: [
          {
            httpStatus: 403,
            responseHttpStatus: 200,
            responsePagePath: '/index.html',
            ttl: cdk.Duration.minutes(1),
          },
          {
            httpStatus: 404,
            responseHttpStatus: 200,
            responsePagePath: '/index.html',
            ttl: cdk.Duration.minutes(1),
          },
        ],
      },
    );

    // 4. DynamoDB single-table for SHA-256 cache + audit history (On-Demand)
    const auditsTable = new dynamodb.Table(this, 'AuditsTable', {
      partitionKey: { name: 'PK', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'SK', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: 'ttl',
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // 5. Explicit CloudWatch LogGroup with 7-day retention to avoid log sprawl
    const apiLogGroup = new logs.LogGroup(this, 'ApiLambdaLogGroup', {
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // 6. AWS Lambda (Python 3.12 on ARM64 / Graviton2)
    const bedrockModelId = 'us.amazon.nova-lite-v1:0';
    const apiLambda = new lambda.Function(this, 'ApiLambda', {
      runtime: lambda.Runtime.PYTHON_3_12,
      architecture: lambda.Architecture.ARM_64,
      handler: 'lambda_handler.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '../../backend'), {
        exclude: ['**/__pycache__', '**/*.pyc', '.pytest_cache'],
      }),
      memorySize: 512,
      timeout: cdk.Duration.seconds(30),
      logGroup: apiLogGroup,
      environment: {
        AUDITS_TABLE_NAME: auditsTable.tableName,
        DATA_BUCKET_NAME: dataBucket.bucketName,
        BEDROCK_MODEL_ID: bedrockModelId,
        ALLOWED_ORIGIN: '*',
      },
    });

    // Least-privilege IAM permissions
    dataBucket.grantReadWrite(apiLambda);
    auditsTable.grantReadWriteData(apiLambda);
    apiLambda.addToRolePolicy(
      new iam.PolicyStatement({
        sid: 'AllowBedrockNovaLiteConverse',
        actions: ['bedrock:InvokeModel'],
        resources: [
          'arn:aws:bedrock:*::foundation-model/amazon.nova-lite-v1:0',
          `arn:aws:bedrock:${this.region}:${this.account}:inference-profile/${bedrockModelId}`,
        ],
      }),
    );

    // 7. Amazon API Gateway HTTP API with CORS
    const httpApi = new apigwv2.HttpApi(this, 'BioOpsHttpApi', {
      apiName: 'bioops-finops-http-api',
      description: 'HTTP API for BioOps FinOps Nextflow cost & OOM auditor',
      corsPreflight: {
        allowHeaders: ['Content-Type', 'Authorization'],
        allowMethods: [
          apigwv2.CorsHttpMethod.GET,
          apigwv2.CorsHttpMethod.POST,
          apigwv2.CorsHttpMethod.DELETE,
          apigwv2.CorsHttpMethod.OPTIONS,
        ],
        allowOrigins: ['*'],
        maxAge: cdk.Duration.hours(1),
      },
    });

    const lambdaIntegration = new HttpLambdaIntegration(
      'ApiLambdaIntegration',
      apiLambda,
    );

    httpApi.addRoutes({
      path: '/health',
      methods: [apigwv2.HttpMethod.GET],
      integration: lambdaIntegration,
    });
    httpApi.addRoutes({
      path: '/samples',
      methods: [apigwv2.HttpMethod.GET],
      integration: lambdaIntegration,
    });
    httpApi.addRoutes({
      path: '/analyze',
      methods: [apigwv2.HttpMethod.POST],
      integration: lambdaIntegration,
    });
    httpApi.addRoutes({
      path: '/history',
      methods: [apigwv2.HttpMethod.GET, apigwv2.HttpMethod.DELETE],
      integration: lambdaIntegration,
    });
    httpApi.addRoutes({
      path: '/history/{id}',
      methods: [apigwv2.HttpMethod.GET, apigwv2.HttpMethod.DELETE],
      integration: lambdaIntegration,
    });

    // Stack outputs for frontend integration and demo verification
    new cdk.CfnOutput(this, 'ApiUrl', {
      value: httpApi.apiEndpoint,
      description: 'Base URL for BioOps FinOps HTTP API',
    });
    new cdk.CfnOutput(this, 'CloudFrontUrl', {
      value: `https://${frontendDistribution.distributionDomainName}`,
      description: 'Public HTTPS URL for BioOps FinOps Dashboard',
    });
    new cdk.CfnOutput(this, 'FrontendBucketName', {
      value: frontendBucket.bucketName,
      description: 'S3 bucket hosting the React + Vite frontend',
    });
    new cdk.CfnOutput(this, 'DataBucketName', {
      value: dataBucket.bucketName,
      description: 'Private S3 bucket storing traces, configs, and JSON reports',
    });
    new cdk.CfnOutput(this, 'AuditsTableName', {
      value: auditsTable.tableName,
      description: 'DynamoDB table for SHA-256 cache and audit history',
    });
    new cdk.CfnOutput(this, 'LambdaFunctionName', {
      value: apiLambda.functionName,
      description: 'ARM64 Python 3.12 Lambda function name',
    });
  }
}

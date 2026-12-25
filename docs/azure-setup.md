# Azure setup

You need four Azure resources. Use the same region for all of them (for example East US).

1. **Resource group** and a **storage account** (Standard, any replication). Video Indexer needs a storage account.
2. **Azure OpenAI**: deploy a chat model (for example `gpt-4o`) and an embedding model (`text-embedding-3-small`).
   For the endpoint value keep only the part up to `.com` (for example `https://my-resource.openai.azure.com`).
3. **Azure AI Search**: the Free tier is enough for the two rule PDFs. Create no index by hand; the indexing script creates it.
4. **Azure AI Video Indexer** (ARM account): attach the storage account from step 1.
   Under *Access control (IAM)* give your own user the role **Video Indexer Account Contributor** on the account.
   The app logs in with `DefaultAzureCredential`, so locally run:

```bash
az login --tenant <tenant-id> --use-device-code
```

Then copy `.env.example` to `.env` and fill it in. Never commit `.env`.

Video Indexer and Azure OpenAI are billed per use. Stop or delete the resource group when you are done testing.

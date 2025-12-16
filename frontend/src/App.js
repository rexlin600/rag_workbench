import React from 'react';
import { Route, Routes } from 'react-router-dom';
import MainLayout from './components/Layout/MainLayout';
import ChunkingStrategyConfig from './pages/ConfigManage/ChunkingStrategyConfig';
import EmbeddingModelConfig from './pages/ConfigManage/EmbeddingModelConfig';
import LoadingConfig from './pages/ConfigManage/LoadingConfig';
import ParsingToolConfig from './pages/ConfigManage/ParsingToolConfig';
import RerankModelConfig from './pages/ConfigManage/RerankModelConfig';
import VectorDatabaseConfig from './pages/ConfigManage/VectorDatabaseConfig';
import DocumentChunk from './pages/FunctionDebug/DocumentChunk';
import DocumentEmbed from './pages/FunctionDebug/DocumentEmbed';
import DocumentLoad from './pages/FunctionDebug/DocumentLoad';
import DocumentParse from './pages/FunctionDebug/DocumentParse';
import SimilaritySearch from './pages/FunctionDebug/SimilaritySearch';
import VectorStore from './pages/FunctionDebug/VectorStore';
import LoadDocument from './pages/ResourceManage/BaseDocument';
import ChunkDocument from './pages/ResourceManage/ChunkDocument';
import EmbeddingDocumentManage from './pages/ResourceManage/EmbeddingDocument';
import VectorCollectionManage from './pages/ResourceManage/VectorCollectionManage';

function App() {
  return (
    <MainLayout>
      <Routes>
        {/* 功能调试路由 */}
        <Route path="/" element={<DocumentLoad />} />
        <Route path="/function-debug/load" element={<DocumentLoad />} />
        <Route path="/function-debug/chunk" element={<DocumentChunk />} />
        <Route path="/function-debug/parse" element={<DocumentParse />} />
        <Route path="/function-debug/embed" element={<DocumentEmbed />} />
        <Route path="/function-debug/vector-store" element={<VectorStore />} />
        <Route path="/function-debug/search" element={<SimilaritySearch />} />
        
        {/* 配置管理路由 */}
        <Route path="/config/loading-config" element={<LoadingConfig />} />
        <Route path="/config/chunking-strategies" element={<ChunkingStrategyConfig />} />
        <Route path="/config/parsing-tools" element={<ParsingToolConfig />} />
        <Route path="/config/embedding-models" element={<EmbeddingModelConfig />} />
        <Route path="/config/rerank-models" element={<RerankModelConfig />} />
        <Route path="/config/vector-databases" element={<VectorDatabaseConfig />} />
        
        {/* 资源管理路由 */}
        <Route path="/resource/load-document" element={<LoadDocument />} />
        <Route path="/resource/chunk-document" element={<ChunkDocument />} />
        <Route path="/resource/embedding-document" element={<EmbeddingDocumentManage />} />
        <Route path="/resource/vector-collection" element={<VectorCollectionManage />} />
      </Routes>
    </MainLayout>
  );
}

export default App;

import { QuestionCircleOutlined, ScissorOutlined } from '@ant-design/icons';
import {
    Button,
    Card,
    Checkbox,
    Col,
    Descriptions,
    Empty,
    Input,
    InputNumber,
    message,
    Radio,
    Row,
    Select,
    Space,
    Tabs,
    Tag,
    Tooltip,
    Typography
} from 'antd';
import React, { useEffect, useMemo, useState } from 'react';
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter';
import { vscDarkPlus } from 'react-syntax-highlighter/dist/cjs/styles/prism';
import { configAPI, functionAPI } from '../../api';

const { Title, Text } = Typography;
const { Option } = Select;

const DocumentChunk = () => {
  const [loadedFiles, setLoadedFiles] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [allStrategies, setAllStrategies] = useState([]);
  const [filterType, setFilterType] = useState('basic'); // 'basic', 'precise_control', 'experimental'
  const [selectedStrategy, setSelectedStrategy] = useState(null);
  const [strategyParams, setStrategyParams] = useState({});
  const [loading, setLoading] = useState(false);
  const [chunkResult, setChunkResult] = useState(null);

  // Category 标签映射和颜色
  const categoryLabels = {
    basic: '基础策略',
    precise_control: '精确控制策略',
    experimental: '实验性策略',
  };

  const categoryColors = {
    basic: '#52c41a',      // 绿色
    precise_control: '#eb2f96', // 粉红色
    experimental: '#fa8c16',    // 橙色
  };

  // 获取策略图标（支持从配置文件中读取emoji图标）
  const getStrategyIcon = (strategy) => {
    // 优先使用配置文件中的icon字段（emoji）
    if (strategy && strategy.icon) {
      return <span style={{ fontSize: 14, marginRight: 4 }}>{strategy.icon}</span>;
    }
    // 如果没有icon字段，使用默认emoji（向后兼容）
    const strategyId = typeof strategy === 'string' ? strategy : (strategy?.id || strategy?.name);
    const defaultIcons = {
      no_chunk: '🚫',
      smart: '🤖',
      simple: '⬜',
      by_hierarchy: '🏢',
      by_page: '📄',
      token: '🔢',
      semantic: '🔬',
    };
    const emoji = defaultIcons[strategyId] || '🤖';
    return <span style={{ fontSize: 14, marginRight: 4 }}>{emoji}</span>;
  };

  // 根据筛选类型过滤策略
  const strategies = useMemo(() => {
    // 按 category 筛选
    return allStrategies.filter(s => s.category === filterType);
  }, [allStrategies, filterType]);

  // 当筛选类型改变时，清空选中的策略
  useEffect(() => {
    setSelectedStrategy(null);
    setStrategyParams({});
  }, [filterType]);

  // 获取已加载的文件列表（通过后端API）
  useEffect(() => {
    const loadFiles = async () => {
      try {
        // 获取所有文件，使用较大的page_size来获取所有文件
        // 后端接口：GET /api/load/files?page=1&page_size=1000
        const res = await functionAPI.getLoadedFiles(1, 1000);
        if (res.success) {
          setLoadedFiles(res.files || []);
          if (res.files && res.files.length === 0) {
            message.info('暂无已加载的文档文件');
          }
        } else {
          message.error('获取文件列表失败');
        }
      } catch (error) {
        console.error('加载文件列表失败:', error);
        message.error('加载文件列表失败: ' + (error.message || '未知错误'));
        setLoadedFiles([]);
      }
    };
    loadFiles();
  }, []);

  // 获取分块策略
  useEffect(() => {
    configAPI.getChunkingStrategies().then((res) => {
      const strategies = res.chunking_strategies || [];
      // 适配新格式（id）和旧格式（name）的兼容
      const normalizedStrategies = strategies.map((strategy) => ({
        ...strategy,
        id: strategy.id || strategy.name, // 优先使用 id
        name: strategy.name || strategy.id, // 保留 name 用于向后兼容
        category: strategy.category || 'general', // 默认 category
      }));
      // 保持配置文件中的原始顺序，不进行排序
      setAllStrategies(normalizedStrategies);
    }).catch((error) => {
      console.error('加载分块策略失败:', error);
      message.error('加载分块策略失败');
    });
  }, []);

  // 当选择策略时，初始化参数
  useEffect(() => {
    if (selectedStrategy) {
      const strategy = allStrategies.find((s) => s.id === selectedStrategy || s.name === selectedStrategy);
      if (strategy) {
        const params = {};
        strategy.parameters?.forEach((param) => {
          // 处理默认值：如果是数组，需要深拷贝
          if (param.type === 'array' && Array.isArray(param.default)) {
            params[param.name] = [...param.default];
          } else {
            params[param.name] = param.default;
          }
        });
        setStrategyParams(params);
      }
    }
  }, [selectedStrategy, allStrategies]);

  const handleChunk = async () => {
    if (!selectedFile || !selectedStrategy) {
      message.warning('请选择文件和分块策略');
      return;
    }

    setLoading(true);
    try {
      // selectedFile 是从后端API返回的 file_path，由后端管理文件路径
      // 使用 strategy_id（新格式），后端会同时支持 strategy_name（向后兼容）
      const chunkRes = await functionAPI.chunkDocument({
        file_path: selectedFile, // 使用后端返回的完整文件路径
        strategy_id: selectedStrategy, // 使用策略ID
        parameters: strategyParams,
      });

      if (chunkRes.success) {
        setChunkResult(chunkRes.data);
        message.success('文档分块成功！');
      } else {
        throw new Error('分块失败');
      }
    } catch (error) {
      message.error(`分块失败: ${error.message}`);
    } finally {
      setLoading(false);
    }
  };

  const selectedStrategyObj = allStrategies.find((s) => s.id === selectedStrategy || s.name === selectedStrategy);
  const selectedFileInfo = loadedFiles.find(f => f.file_path === selectedFile);

  return (
    <div>
      <Title level={2}>
        <ScissorOutlined /> 文档分块
      </Title>
      <Text type="secondary" style={{ fontSize: 14, display: 'block', marginBottom: 16 }}>
        对已加载的文档进行分块处理，会保存分块后的文档～
      </Text>

      <Row gutter={[24, 24]}>
        {/* 左侧：配置区域 */}
        <Col xs={24} lg={10}>
          <Card 
            title="文件与配置" 
            style={{ height: '100%' }}
            headStyle={{ padding: '12px 20px' }}
            bodyStyle={{ padding: '16px 20px' }}
          >
            <Space direction="vertical" size="middle" style={{ width: '100%' }}>
              {/* 选择已加载的文档 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  选择已加载的文档
                </Text>
                <Select
                  style={{ width: '100%' }}
                  placeholder="请选择文档"
                  value={selectedFile}
                  onChange={setSelectedFile}
                  showSearch
                  size="middle"
                  optionFilterProp="children"
                  filterOption={(input, option) =>
                    (option?.children || '').toString().toLowerCase().includes(input.toLowerCase())
                  }
                >
                  {loadedFiles.map((file) => (
                    <Option key={file.file_path} value={file.file_path}>
                      {file.file_name}
                    </Option>
                  ))}
                </Select>
                {selectedFileInfo && (
                  <div style={{ 
                    marginTop: 8,
                    display: 'flex',
                    flexWrap: 'wrap',
                    gap: '6px',
                    alignItems: 'center',
                  }}>
                    <Tag color="green" style={{ margin: 0 }}>{selectedFileInfo.file_name}</Tag>
                    {selectedFileInfo.file_size && (
                      <Tag color="blue" style={{ margin: 0 }}>
                        {(selectedFileInfo.file_size / 1024).toFixed(2)} KB
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.file_type && (
                      <Tag color="cyan" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.file_type}
                      </Tag>
                    )}
                    {selectedFileInfo.metadata?.loader_type && (
                      <Tag color="purple" style={{ margin: 0 }}>
                        {selectedFileInfo.metadata.loader_type}
                      </Tag>
                    )}
                  </div>
                )}
              </div>

              {/* 选择分块策略和执行分块按钮 */}
              <div>
                <Text strong style={{ display: 'block', marginBottom: 8, fontSize: 13 }}>
                  分块策略
                </Text>
                {/* 筛选选项 */}
                <div style={{ marginBottom: 8 }}>
                  <Radio.Group
                    value={filterType}
                    onChange={(e) => setFilterType(e.target.value)}
                    size="small"
                    style={{ width: '100%', display: 'flex', flexWrap: 'wrap', gap: '8px' }}
                  >
                    {[
                      { value: 'basic', label: '基础策略', color: categoryColors.basic },
                      { value: 'precise_control', label: '精确控制', color: categoryColors.precise_control },
                      { value: 'experimental', label: '实验性', color: categoryColors.experimental },
                    ].map((item) => {
                      const isSelected = filterType === item.value;
                      return (
                        <Radio.Button
                          key={item.value}
                          value={item.value}
                          style={{
                            height: '36px',
                            lineHeight: '36px',
                            borderRadius: '6px',
                            border: `1.5px solid ${isSelected ? item.color : '#d9d9d9'}`,
                            backgroundColor: isSelected ? item.color : '#fff',
                            color: isSelected ? '#fff' : '#595959',
                            fontWeight: isSelected ? 500 : 400,
                            transition: 'all 0.3s',
                            boxShadow: isSelected ? `0 2px 4px rgba(0,0,0,0.12)` : 'none',
                          }}
                        >
                          {item.label}
                        </Radio.Button>
                      );
                    })}
                  </Radio.Group>
                </div>
                <Row gutter={8} align="middle">
                  <Col flex="auto">
                    <Select
                      style={{ width: '100%' }}
                      placeholder="请选择分块策略"
                      value={selectedStrategy}
                      onChange={setSelectedStrategy}
                      disabled={!selectedFile}
                      size="middle"
                      showSearch
                      optionFilterProp="children"
                      filterOption={(input, option) =>
                        (option?.children || '').toString().toLowerCase().includes(input.toLowerCase())
                      }
                    >
                      {strategies.map((strategy) => (
                        <Option key={strategy.id || strategy.name} value={strategy.id || strategy.name}>
                          <Space>
                            {getStrategyIcon(strategy)}
                            <span>{strategy.display_name}</span>
                          </Space>
                        </Option>
                      ))}
                    </Select>
                  </Col>
                  <Col flex="none">
                    <Button
                      type="primary"
                      size="middle"
                      onClick={handleChunk}
                      loading={loading}
                      disabled={!selectedFile || !selectedStrategy}
                    >
                      {loading ? '分块中...' : '执行分块'}
                    </Button>
                  </Col>
                </Row>
                {/* 适用场景提示 */}
                {selectedStrategyObj && selectedStrategyObj.use_cases && selectedStrategyObj.use_cases.length > 0 && (
                  <div style={{ marginTop: 8, marginBottom: 4 }}>
                    <Text type="secondary" style={{ fontSize: 12, color: '#8c8c8c' }}>
                      适用场景：{selectedStrategyObj.use_cases.join('、')}
                    </Text>
                  </div>
                )}
              </div>

              {/* 配置分块参数 */}
              {selectedStrategyObj && selectedStrategyObj.parameters && selectedStrategyObj.parameters.length > 0 && (
                <div>
                  <Text strong style={{ display: 'block', marginBottom: 12, fontSize: 14, color: '#262626' }}>
                    分块参数
                  </Text>
                  <Space direction="vertical" style={{ width: '100%' }} size={10}>
                    {selectedStrategyObj.parameters.map((param, index) => (
                      <div 
                        key={param.name}
                        style={{
                          paddingBottom: index < selectedStrategyObj.parameters.length - 1 ? 10 : 0,
                          borderBottom: index < selectedStrategyObj.parameters.length - 1 ? '1px solid #f0f0f0' : 'none',
                        }}
                      >
                        {param.type === 'boolean' ? (
                          <div>
                            <Checkbox
                              checked={strategyParams[param.name] || false}
                              onChange={(e) =>
                                setStrategyParams({
                                  ...strategyParams,
                                  [param.name]: e.target.checked,
                                })
                              }
                              style={{ 
                                fontSize: 14,
                                lineHeight: '22px',
                              }}
                            >
                              <Text style={{ fontSize: 14, color: '#262626' }}>
                                {param.name}
                              </Text>
                            </Checkbox>
                            {param.description && (
                              <div style={{ marginTop: 4, marginLeft: 24 }}>
                                <Text type="secondary" style={{ fontSize: 12, color: '#8c8c8c' }}>
                                  {param.description}
                                </Text>
                              </div>
                            )}
                          </div>
                        ) : param.type === 'select' && param.ui_hint === 'radio' && param.options ? (
                          <div>
                            {param.name === 'quality_mode' && selectedStrategyObj?.id === 'smart' ? (
                              <>
                                <div style={{ marginBottom: 6 }}>
                                  <Text strong style={{ fontSize: 14, color: '#262626' }}>
                                    {param.name}:
                                  </Text>
                                </div>
                                <Radio.Group
                                  value={strategyParams[param.name]}
                                  onChange={(e) =>
                                    setStrategyParams({
                                      ...strategyParams,
                                      [param.name]: e.target.value,
                                    })
                                  }
                                  style={{ width: '100%' }}
                                >
                                  <Space direction="horizontal" size={16} style={{ width: '100%', flexWrap: 'wrap' }}>
                                    {param.options.map((option, idx) => {
                                      const optValue = typeof option === 'object' ? option.value : option;
                                      const optLabel = typeof option === 'object' ? option.label : option;
                                      const optDescription = typeof option === 'object' ? option.description : null;
                                      return (
                                        <Radio key={idx} value={optValue}>
                                          <Space size={4}>
                                            <Text style={{ fontSize: 14 }}>{optLabel}</Text>
                                            {optDescription && (
                                              <Tooltip title={optDescription}>
                                                <QuestionCircleOutlined style={{ fontSize: 12, color: '#8c8c8c', cursor: 'help' }} />
                                              </Tooltip>
                                            )}
                                          </Space>
                                        </Radio>
                                      );
                                    })}
                                  </Space>
                                </Radio.Group>
                              </>
                            ) : (
                              <>
                                <div style={{ marginBottom: 6 }}>
                                  <Text strong style={{ fontSize: 14, color: '#262626' }}>
                                    {param.name}:
                                  </Text>
                                  {param.description && (
                                    <Text type="secondary" style={{ fontSize: 12, color: '#8c8c8c', marginLeft: 8 }}>
                                      {param.description}
                                    </Text>
                                  )}
                                </div>
                                <Radio.Group
                                  value={strategyParams[param.name]}
                                  onChange={(e) =>
                                    setStrategyParams({
                                      ...strategyParams,
                                      [param.name]: e.target.value,
                                    })
                                  }
                                  style={{ width: '100%' }}
                                >
                                  <Space direction="vertical" size={6} style={{ width: '100%' }}>
                                    {param.options.map((option, idx) => {
                                      const optValue = typeof option === 'object' ? option.value : option;
                                      const optLabel = typeof option === 'object' ? option.label : option;
                                      return (
                                        <Radio key={idx} value={optValue} style={{ display: 'block', height: 'auto', lineHeight: '22px' }}>
                                          <Text style={{ fontSize: 14 }}>{optLabel}</Text>
                                        </Radio>
                                      );
                                    })}
                                  </Space>
                                </Radio.Group>
                              </>
                            )}
                          </div>
                        ) : (
                          <div>
                            <div style={{ marginBottom: 6 }}>
                              <Text strong style={{ fontSize: 14, color: '#262626' }}>
                                {param.name}:
                              </Text>
                              {param.min !== undefined && param.max !== undefined && (
                                <Text type="secondary" style={{ fontSize: 12, color: '#8c8c8c', marginLeft: 4 }}>
                                  ({param.min} - {param.max})
                                </Text>
                              )}
                            </div>
                            {param.description && (
                              <div style={{ marginBottom: 6 }}>
                                <Text type="secondary" style={{ fontSize: 12, color: '#8c8c8c' }}>
                                  {param.description}
                                </Text>
                              </div>
                            )}
                            {param.type === 'integer' ? (
                              <InputNumber
                                style={{ width: '100%' }}
                                value={strategyParams[param.name]}
                                onChange={(value) =>
                                  setStrategyParams({
                                    ...strategyParams,
                                    [param.name]: value,
                                  })
                                }
                                min={param.min}
                                max={param.max}
                                placeholder={param.default !== undefined ? `默认值: ${param.default}` : undefined}
                                size="middle"
                              />
                            ) : param.type === 'float' ? (
                              <InputNumber
                                style={{ width: '100%' }}
                                value={strategyParams[param.name]}
                                onChange={(value) =>
                                  setStrategyParams({
                                    ...strategyParams,
                                    [param.name]: value,
                                  })
                                }
                                min={param.min}
                                max={param.max}
                                step={0.1}
                                placeholder={param.default !== undefined ? `默认值: ${param.default}` : undefined}
                                size="middle"
                              />
                            ) : param.type === 'array' ? (
                              <div>
                                {(param.name === 'headers_to_split_on' || param.name === 'title_levels') && param.options ? (
                                  <Checkbox.Group
                                    value={strategyParams[param.name] || []}
                                    onChange={(checkedValues) =>
                                      setStrategyParams({
                                        ...strategyParams,
                                        [param.name]: checkedValues,
                                      })
                                    }
                                    style={{ width: '100%' }}
                                    options={param.options.map(opt => {
                                      // 支持新格式（对象）和旧格式（值）
                                      const value = typeof opt === 'object' ? opt.value : opt;
                                      const label = typeof opt === 'object' ? opt.label : `标题 ${opt} 级`;
                                      return { label, value };
                                    })}
                                  />
                                ) : param.name === 'separators' && param.options ? (
                                  <Select
                                    style={{ width: '100%' }}
                                    value={strategyParams[param.name] ? JSON.stringify(strategyParams[param.name]) : undefined}
                                    onChange={(value) =>
                                      setStrategyParams({
                                        ...strategyParams,
                                        [param.name]: JSON.parse(value),
                                      })
                                    }
                                    placeholder="选择分隔符配置"
                                    size="middle"
                                  >
                                    {param.options.map((option, idx) => {
                                      // 支持新格式（对象包含 value 和 label）和旧格式（数组）
                                      let optionValue, optionLabel;
                                      if (typeof option === 'object' && option.value !== undefined) {
                                        optionValue = option.value;
                                        optionLabel = option.label;
                                      } else {
                                        optionValue = option;
                                        // 为数组类型的分隔符生成标签
                                        if (Array.isArray(option)) {
                                          optionLabel = option.map(sep => {
                                            if (sep === '\n\n') return '段落';
                                            if (sep === '\n') return '换行';
                                            if (sep === ' ') return '空格';
                                            if (sep === '') return '字符';
                                            if (sep === '. ') return '句号';
                                            return sep;
                                          }).join(' > ');
                                        } else {
                                          optionLabel = option;
                                        }
                                      }
                                      const optionStr = JSON.stringify(optionValue);
                                      return (
                                        <Option key={idx} value={optionStr}>
                                          {optionLabel}
                                        </Option>
                                      );
                                    })}
                                  </Select>
                                ) : (
                                  <Text type="secondary">数组类型参数（待实现）</Text>
                                )}
                              </div>
                            ) : (param.type === 'select' || param.type === 'string') && param.options ? (
                              param.name === 'separator' && selectedStrategyObj?.id === 'simple' ? (
                                <Row gutter={12}>
                                  <Col span={12}>
                                    <Select
                                      style={{ width: '100%' }}
                                      value={strategyParams[param.name]}
                                      onChange={(value) =>
                                        setStrategyParams({
                                          ...strategyParams,
                                          [param.name]: value,
                                        })
                                      }
                                      placeholder={param.default !== undefined ? `默认值: ${param.default}` : '请选择'}
                                      size="middle"
                                    >
                                      {param.options.map((option, idx) => {
                                        // 支持新格式（对象）和旧格式（字符串）
                                        if (typeof option === 'object' && option.value !== undefined) {
                                          return (
                                            <Option key={idx} value={option.value}>
                                              {option.label || option.value}
                                            </Option>
                                          );
                                        } else {
                                          return (
                                            <Option key={idx} value={option}>
                                              {option}
                                            </Option>
                                          );
                                        }
                                      })}
                                    </Select>
                                  </Col>
                                  <Col span={12}>
                                    {(() => {
                                      const selectedValue = strategyParams[param.name] || param.default || '\n\n';
                                      const separatorExamples = {
                                        '\n': '这是第一行文本内容，包含了完整的句子和说明。\n这是第二行文本内容，展示了换行符的分隔效果。\n这是第三行文本内容，可以看到每行都是独立的块。',
                                        '\n\n': '这是第一个段落的完整内容。段落通常包含多个句子，用来表达一个完整的观点或信息。这个示例展示了双换行符如何将文档分隔成不同的段落块。\n\n这是第二个段落的完整内容。每个段落之间通过双换行符分隔，这样可以保持段落的完整性和语义连贯性。这种分隔方式适合处理长文档和结构化的文本内容。\n\n这是第三个段落的内容。通过这种方式，文档可以被切分成多个独立的段落块，每个块都保持其原有的语义完整性。',
                                        '---': '第一部分：这是文档的第一个章节内容。这部分包含了重要的信息点和详细的说明。使用三连字符作为分隔符，可以将文档按照章节或部分进行划分。\n---\n第二部分：这是文档的第二个章节内容。每个部分都是独立的块，可以包含多个段落和详细信息。这种分隔方式适合处理结构化的技术文档或报告。\n---\n第三部分：这是文档的第三个章节内容。通过三连字符分隔，每个部分都能保持其完整性和独立性，便于后续的处理和检索。',
                                        ',': '项目1,项目2,项目3,项目4,项目5',
                                        ';': '字段1;字段2;字段3;字段4;字段5',
                                        '。': '这是第一句话的完整内容，展示了中文句号作为分隔符的效果。这是第二句话的完整内容，可以看到每句话都被句号分隔成了独立的块。这是第三句话的完整内容，这种分隔方式适合处理中文文档。',
                                        '！': '这是第一个句子的完整内容，使用中文叹号作为分隔符！这是第二个句子的完整内容，展示了叹号在分隔文本时的作用！这是第三个句子的完整内容，可以看到每个句子都是独立的块！',
                                        '. ': 'This is the first sentence with complete content, demonstrating how period and space work as a separator. This is the second sentence with full context, showing how each sentence becomes an independent chunk. This is the third sentence with detailed information, illustrating the effectiveness of this separation method for English documents.',
                                        '! ': 'This is the first sentence with complete content, using exclamation mark and space as separator! This is the second sentence with full context, demonstrating how exclamation marks divide text! This is the third sentence with detailed information, showing that each sentence becomes an independent chunk!',
                                        '？': '这是第一个问题的完整内容，使用中文问号作为分隔符？这是第二个问题的完整内容，展示了问号在分隔文本时的作用？这是第三个问题的完整内容，可以看到每个问题都是独立的块？',
                                        '? ': 'This is the first question with complete content, using question mark and space as separator? This is the second question with full context, demonstrating how question marks divide text? This is the third question with detailed information, showing that each question becomes an independent chunk?',
                                      };
                                      const exampleText = separatorExamples[selectedValue] || `示例文本段落一${selectedValue}示例文本段落二${selectedValue}示例文本段落三`;
                                      return (
                                        <div style={{ 
                                          padding: '12px', 
                                          backgroundColor: '#f5f5f5', 
                                          borderRadius: '4px',
                                          border: '1px solid #e8e8e8',
                                          minHeight: '80px',
                                          maxHeight: '150px',
                                          overflowY: 'auto'
                                        }}>
                                          <Text type="secondary" style={{ fontSize: 12, lineHeight: '1.6', whiteSpace: 'pre-wrap', wordBreak: 'break-word', display: 'block' }}>
                                            {exampleText}
                                          </Text>
                                        </div>
                                      );
                                    })()}
                                  </Col>
                                </Row>
                              ) : (
                                <Select
                                  style={{ width: '100%' }}
                                  value={strategyParams[param.name]}
                                  onChange={(value) =>
                                    setStrategyParams({
                                      ...strategyParams,
                                      [param.name]: value,
                                    })
                                  }
                                  placeholder={param.default !== undefined ? `默认值: ${param.default}` : '请选择'}
                                  size="middle"
                                >
                                  {param.options.map((option, idx) => {
                                    // 支持新格式（对象）和旧格式（字符串）
                                    if (typeof option === 'object' && option.value !== undefined) {
                                      return (
                                        <Option key={idx} value={option.value}>
                                          {option.label || option.value}
                                        </Option>
                                      );
                                    } else {
                                      return (
                                        <Option key={idx} value={option}>
                                          {option}
                                        </Option>
                                      );
                                    }
                                  })}
                                </Select>
                              )
                            ) : param.type === 'string' && !param.options ? (
                              <Input
                                style={{ width: '100%' }}
                                value={strategyParams[param.name]}
                                onChange={(e) =>
                                  setStrategyParams({
                                    ...strategyParams,
                                    [param.name]: e.target.value,
                                  })
                                }
                                placeholder={param.default !== undefined ? `默认值: ${param.default}` : '请输入'}
                                size="middle"
                              />
                            ) : null}
                          </div>
                        )}
                      </div>
                    ))}
                  </Space>
                </div>
              )}
            </Space>
          </Card>
        </Col>

        {/* 右侧：分块结果区域 */}
        <Col xs={24} lg={14}>
          <Card 
            title={
              <Space>
                <ScissorOutlined />
                <Text strong>分块结果</Text>
              </Space>
            }
            style={{ height: '100%' }}
          >
            {chunkResult ? (
              <Tabs
                items={[
                  {
                    key: 'metadata',
                    label: '元数据',
                    children: (
                      <Descriptions bordered column={2}>
                        <Descriptions.Item label="文件名">
                          {chunkResult.metadata?.filename}
                        </Descriptions.Item>
                        <Descriptions.Item label="分块策略">
                          <Tag color="blue">{chunkResult.metadata?.chunking_strategy || selectedStrategy}</Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="分块数量">
                          <Tag color="green">{chunkResult.chunks?.length || 0}</Tag>
                        </Descriptions.Item>
                        <Descriptions.Item label="时间戳">
                          {chunkResult.metadata?.timestamp || new Date().toISOString()}
                        </Descriptions.Item>
                      </Descriptions>
                    ),
                  },
                  {
                    key: 'chunks',
                    label: '分块预览',
                    children: (
                      <div>
                        <div style={{ marginBottom: 16 }}>
                          <Text strong>共 {chunkResult.chunks?.length || 0} 个分块</Text>
                        </div>
                        <SyntaxHighlighter
                          language="json"
                          style={vscDarkPlus}
                          customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                        >
                          {JSON.stringify(
                            chunkResult.chunks?.slice(0, 10),
                            null,
                            2
                          )}
                        </SyntaxHighlighter>
                      </div>
                    ),
                  },
                  {
                    key: 'raw',
                    label: '原始数据',
                    children: (
                      <SyntaxHighlighter
                        language="json"
                        style={vscDarkPlus}
                        customStyle={{ maxHeight: '600px', overflow: 'auto', borderRadius: '4px' }}
                      >
                        {JSON.stringify(chunkResult, null, 2)}
                      </SyntaxHighlighter>
                    ),
                  },
                ]}
              />
            ) : (
              <Empty 
                description={
                  <Space direction="vertical">
                    <Text type="secondary">暂无分块结果</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      请选择文档和分块策略后点击"执行分块"
                    </Text>
                  </Space>
                }
              />
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
};

export default DocumentChunk;

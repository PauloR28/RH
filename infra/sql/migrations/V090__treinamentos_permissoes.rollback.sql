-- Rollback da V090. Remove so as chaves treinamentos.*; o autoatendimento (onboarding.*) da Qualidade fica.
IF OBJECT_ID('dbo.perfil_permissoes', 'U') IS NOT NULL DELETE FROM dbo.perfil_permissoes WHERE chave_permissao IN ('treinamentos.visualizar', 'treinamentos.criar', 'treinamentos.editar', 'treinamentos.presenca');
IF OBJECT_ID('dbo.acesso_excecoes', 'U') IS NOT NULL DELETE FROM dbo.acesso_excecoes WHERE chave_permissao IN ('treinamentos.visualizar', 'treinamentos.criar', 'treinamentos.editar', 'treinamentos.presenca');
IF OBJECT_ID('dbo.permissoes', 'U') IS NOT NULL DELETE FROM dbo.permissoes WHERE chave IN ('treinamentos.visualizar', 'treinamentos.criar', 'treinamentos.editar', 'treinamentos.presenca');

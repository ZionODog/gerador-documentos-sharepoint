import React, { useState, useEffect } from 'react';
import api, { baixar } from './api';
import './Historico.css';

function Historico() {
    const [pastas, setPastas] = useState([]);
    const [selectedFolder, setSelectedFolder] = useState(null);
    const [arquivos, setArquivos] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');

    useEffect(() => {
        const fetchPastas = async () => {
            try {
                const response = await api.get(`/pastas`);
                setPastas(response.data);
            } catch (err) {
                setError('Erro ao carregar as pastas. Por favor, verifique a conexão com o servidor.');
                console.error(err);
            } finally {
                setLoading(false);
            }
        };
        fetchPastas();
    }, []);

    const fetchArquivos = async (pasta) => {
        setLoading(true);
        try {
            const response = await api.get(`/documentos_por_pasta/${pasta.id}`);
            setArquivos(response.data);
        } catch (err) {
            setError(`Erro ao carregar arquivos da pasta ${pasta.nome}.`);
            console.error(err);
            setArquivos([]);
        } finally {
            setLoading(false);
        }
    };

    const handleFolderSelect = (pasta) => {
        setSelectedFolder(pasta);
        fetchArquivos(pasta);
    };

    const handleDownload = async (doc) => {
        try {
            const response = await api.get(`/documentos/${doc.id}/arquivo`, { responseType: 'blob' });
            baixar(response, doc.arquivo);
        } catch (err) {
            console.error("Erro ao baixar o arquivo:", err);
            alert("Erro ao baixar o arquivo.");
        }
    };

    if (loading) {
        return <div className="historico-container">Carregando...</div>;
    }

    if (error) {
        return <div className="historico-container error-message">{error}</div>;
    }

    return (
        <div className="historico-container">
            <h2>📂 Histórico de Documentos</h2>
            
            {!selectedFolder ? (
                <div>
                    <p>Selecione uma pasta para ver os arquivos:</p>
                    <div className="pastas-lista">
                        {pastas.length === 0 ? (
                            <p>Nenhuma pasta encontrada.</p>
                        ) : (
                            pastas.map((pasta, index) => (
                                <button 
                                    key={index} 
                                    className="pasta-item"
                                    onClick={() => handleFolderSelect(pasta)}
                                >
                                    {pasta.nome} ({pasta.sigla})
                                </button>
                            ))
                        )}
                    </div>
                </div>
            ) : (
                <div className="arquivos-view">
                    <h3>Arquivos em: {selectedFolder.nome}</h3>
                    <button onClick={() => setSelectedFolder(null)}>Voltar para Pastas</button>
                    {arquivos.length === 0 ? (
                        <p>Nenhum arquivo encontrado nesta pasta.</p>
                    ) : (
                        <div className="arquivos-lista">
                            {arquivos.map((doc) => (
                                <div key={doc.id} className="arquivo-item">
                                    <span className='arquivo-filename'>{doc.arquivo} ({doc.situacao})</span>
                                    <button onClick={() => handleDownload(doc)}>
                                        Baixar
                                    </button>
                                </div>
                            ))}
                        </div>
                    )}
                </div>
            )}
        </div>
    );
}

export default Historico;